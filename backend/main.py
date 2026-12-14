"""Scout - our own search engine API.
   POST /ask           ask a question, streamed answer + sources
   POST /admin/crawl   start crawling from a URL   (needs x-admin-key)
   GET  /admin/jobs/id check crawl progress        (needs x-admin-key)
   GET  /search?q=...  search the index
   GET  /stats         how many pages are indexed
"""
import asyncio
import json
import logging
import os
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from answer import build_answer
from crawler import run_job
from security import is_safe_url

ADMIN_KEY = os.getenv("ADMIN_KEY", "")
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]

jobs: dict[str, dict] = {}
background: set[asyncio.Task] = set()   # keep references so tasks are not garbage-collected


async def run_bot():
    """Runs the trading bot beside the API. A bot failure never stops Scout."""
    while True:
        try:
            import trading_bot   # imported here so missing settings cannot break Scout
            await trading_bot.main()
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.getLogger("bot").exception("Bot stopped, retrying in 60s")
            await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # statement_cache_size=0 is required for Supabase's transaction pooler.
    app.state.db = await asyncpg.create_pool(
        os.environ["DATABASE_URL"], min_size=1, max_size=5, statement_cache_size=0)
    await app.state.db.execute(Path(__file__).with_name("schema.sql").read_text())
    bot = None
    if os.getenv("BOT_ENABLED", "false").lower() == "true":
        bot = asyncio.create_task(run_bot())
    yield
    if bot:
        bot.cancel()
    await app.state.db.close()


app = FastAPI(title="Scout", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["*"])


def require_admin(key: str | None):
    if not ADMIN_KEY:
        raise HTTPException(503, "ADMIN_KEY is not configured")
    if not key or not secrets.compare_digest(key, ADMIN_KEY):
        raise HTTPException(401, "invalid admin key")


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/stats")
async def stats():
    row = await app.state.db.fetchrow(
        "select count(*) as pages, count(distinct domain) as domains from pages")
    return dict(row)


@app.get("/search")
async def search(q: str, page: int = 1):
    q = q.strip()[:200]
    if not q:
        return {"results": [], "page": 1}
    page = max(1, min(page, 50))
    rows = await app.state.db.fetch(
        """
        select url, domain, title,
               ts_headline('english', left(content, 30000), query,
                           'StartSel=[[, StopSel=]], MaxWords=35, MinWords=15, MaxFragments=1') as snippet,
               ts_rank_cd(tsv, query) as score
        from pages, websearch_to_tsquery('english', $1) query
        where tsv @@ query
        order by score desc
        limit 10 offset $2
        """, q, (page - 1) * 10)
    return {"results": [dict(r) for r in rows], "page": page}


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


@app.post("/ask")
async def ask(req: AskRequest):
    question = req.question.strip()
    # Natural questions have many words; AND-ing them all finds nothing.
    # Join with OR and let the ranking sort it out.
    words = [w for w in re.findall(r"\w+", question)[:12] if w.lower() != "or"]
    rows = []
    if words:
        rows = await app.state.db.fetch(
            """
            select url, domain, title, left(content, 40000) as content
            from pages, websearch_to_tsquery('english', $1) query
            where tsv @@ query
            order by ts_rank_cd(tsv, query) desc
            limit 5
            """, " or ".join(words))
    text, sources = build_answer(question, [dict(r) for r in rows])

    async def stream():
        yield sse("sources", sources)
        for i in range(0, len(text), 6):
            yield sse("token", text[i:i + 6])
            await asyncio.sleep(0.01)
        yield sse("done", {})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class CrawlRequest(BaseModel):
    url: str
    max_pages: int = Field(20, ge=1, le=500)
    same_domain: bool = True


@app.post("/admin/crawl")
async def start_crawl(req: CrawlRequest, x_admin_key: str | None = Header(None)):
    require_admin(x_admin_key)
    if not await is_safe_url(req.url):
        raise HTTPException(400, "url is not allowed")
    job_id = uuid.uuid4().hex[:8]
    job = {"id": job_id, "seed": req.url, "max_pages": req.max_pages,
           "same_domain": req.same_domain, "status": "running",
           "pages": 0, "skipped": 0, "errors": 0}
    jobs[job_id] = job
    task = asyncio.create_task(run_job(job, app.state.db))
    background.add(task)
    task.add_done_callback(background.discard)
    return job


@app.get("/admin/jobs/{job_id}")
async def job_status(job_id: str, x_admin_key: str | None = Header(None)):
    require_admin(x_admin_key)
    if job_id not in jobs:
        raise HTTPException(404, "unknown job")
    return jobs[job_id]
