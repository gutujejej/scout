"""The crawler: starts at a seed URL, downloads pages, extracts clean text,
stores them, and follows links (breadth-first) up to max_pages."""
import asyncio
import os
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from security import is_safe_url

USER_AGENT = "ScoutBot/0.1 (personal learning project)"
MAX_BYTES = 2_000_000          # never download more than 2 MB per page
MAX_TEXT_CHARS = 200_000
MIN_TEXT_CHARS = 200           # skip near-empty pages
CRAWL_DELAY = float(os.getenv("CRAWL_DELAY", "1.0"))


async def fetch(client: httpx.AsyncClient, url: str, kind: str = "html"):
    """Download one URL. Redirects are followed manually so every hop is
    checked for safety. Returns (final_url, text)."""
    for _ in range(4):
        if not await is_safe_url(url):
            raise ValueError("blocked url")
        async with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as r:
            if r.is_redirect:
                location = r.headers.get("location")
                if not location:
                    raise ValueError("bad redirect")
                url = urljoin(url, location)
                continue
            r.raise_for_status()
            if kind == "html" and "text/html" not in r.headers.get("content-type", ""):
                raise ValueError("not html")
            body = b""
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            return url, body.decode(r.encoding or "utf-8", errors="ignore")
    raise ValueError("too many redirects")


def parse(html: str, base_url: str):
    """HTML -> (title, clean_text, outgoing_links)."""
    soup = BeautifulSoup(html, "html.parser")

    links = set()
    for a in soup.find_all("a", href=True):
        absolute, _ = urldefrag(urljoin(base_url, a["href"]))
        if absolute.startswith(("http://", "https://")):
            links.add(absolute)

    title = soup.title.string.strip() if soup.title and soup.title.string else base_url

    # Wikipedia-style boilerplate: reference lists, citation marks, edit links, menus.
    for el in soup.select(".reflist, .references, .mw-references-wrap, .navbox, "
                          ".reference, .mw-editsection, .hatnote, .sidebar, .noprint, "
                          "#toc, .toc, .metadata, .ambox"):
        el.decompose()

    # Remove everything that is not the page's real content.
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer",
                     "header", "aside", "form"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())[:MAX_TEXT_CHARS]
    return title[:300], text, links


async def allowed_by_robots(client, cache: dict, url: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    rp = cache.get(base)
    if rp is None:
        rp = RobotFileParser()
        try:
            _, txt = await fetch(client, base + "/robots.txt", kind="robots")
            rp.parse(txt.splitlines())
        except Exception:
            rp.parse([])            # no robots.txt -> everything allowed
        cache[base] = rp
    return rp.can_fetch(USER_AGENT, url)


async def run_job(job: dict, pool):
    """Breadth-first crawl. `job` is a dict we update so /admin/jobs can show progress."""
    seed = job["seed"]
    host = urlparse(seed).netloc
    queue, seen, robots = deque([seed]), {seed}, {}

    async with httpx.AsyncClient(timeout=10) as client:
        while queue and job["pages"] < job["max_pages"]:
            url = queue.popleft()
            try:
                if not await allowed_by_robots(client, robots, url):
                    job["skipped"] += 1
                    continue
                final_url, html = await fetch(client, url)
                title, text, links = parse(html, final_url)

                if len(text) >= MIN_TEXT_CHARS:
                    await pool.execute(
                        """insert into pages (url, domain, title, content)
                           values ($1, $2, $3, $4)
                           on conflict (url) do update
                           set title = $3, content = $4, fetched_at = now()""",
                        final_url, urlparse(final_url).netloc, title, text)
                    job["pages"] += 1
                else:
                    job["skipped"] += 1

                for link in links:
                    if link in seen or len(seen) > 50_000:
                        continue
                    if job["same_domain"] and urlparse(link).netloc != host:
                        continue
                    seen.add(link)
                    queue.append(link)
            except Exception:
                job["errors"] += 1
            await asyncio.sleep(CRAWL_DELAY)

    job["status"] = "done"
