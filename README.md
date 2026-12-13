# Scout - our own search engine

```
scout/
├── backend/            -> deploy on Railway
│   ├── main.py         API: /ask (streaming), /search, /stats, /admin/crawl, /admin/jobs/{id}
│   ├── crawler.py      downloads pages, extracts text, follows links
│   ├── answer.py       picks the best passages and cites sources (swap point for a real model)
│   ├── security.py     blocks private/internal URLs (SSRF protection)
│   ├── schema.sql      table + inverted index (runs automatically)
│   ├── requirements.txt
│   ├── Procfile        start command for Railway
│   └── .env.example
└── frontend/           -> deploy on Vercel
    ├── src/App.tsx (Ask/Search tabs), Chat.tsx, SearchView.tsx, Markdown.tsx, api.ts, styles.css
    ├── index.html, package.json, vite.config.ts, tsconfig.json
    └── .env.example
```

## 1. Supabase
Create a project. Go to Project Settings -> Database and copy the connection
string (pooler). That is your `DATABASE_URL`. The table is created automatically
when the backend starts.

## 2. Run the backend locally
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill in DATABASE_URL and ADMIN_KEY
export $(grep -v '^#' .env | xargs)   # Windows: set the variables manually
uvicorn main:app --reload
```
Open http://localhost:8000/docs to try the API.

## 3. Crawl some pages
```bash
curl -X POST http://localhost:8000/admin/crawl \
  -H "x-admin-key: YOUR_ADMIN_KEY" -H "Content-Type: application/json" \
  -d '{"url": "https://en.wikipedia.org/wiki/Transformer_(deep_learning)", "max_pages": 30, "same_domain": true}'
```
It returns a job id. Check progress:
```bash
curl http://localhost:8000/admin/jobs/JOB_ID -H "x-admin-key: YOUR_ADMIN_KEY"
```
Then test: http://localhost:8000/search?q=attention

## 4. Run the frontend locally
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

## 5. Deploy
**Railway:** New project -> Deploy from GitHub repo -> set Root Directory to
`backend`. Add variables `DATABASE_URL`, `ADMIN_KEY`, `ALLOWED_ORIGINS`
(your Vercel URL), `CRAWL_DELAY`. Generate a public domain.

**Vercel:** Import the repo, set Root Directory to `frontend`, add
`VITE_API_URL` = your Railway URL.

## Safety built in
- Crawling needs a secret key (`x-admin-key`).
- Private/internal addresses are blocked, including on redirects.
- robots.txt is respected, with a delay between requests.
- Result snippets are rendered as text, never as raw HTML.

## The Ask page (AI-style chat)
- Streams the answer as it is produced, with numbered citations and source cards.
- Chat history is saved in the browser (localStorage), with New chat, delete, copy, and Stop.
- Today the answer is **extractive**: it quotes the best passages from indexed pages.
  `backend/answer.py` is the single place to plug in a real language model later.

## Roadmap (what we build next, and why)
1. Replace `ts_rank_cd` with our own BM25 ranking (we learn the math).
2. Add embeddings so search matches meaning, not just words.
3. PageRank from the link graph.
4. Spell correction and "did you mean".
5. Later: plug in our own trained model as the ranker or embedder.

## Known limits
- Crawl jobs live in memory; a Railway restart forgets job progress (pages stay saved).
- DNS rebinding is not fully covered; fine for a personal project, harden before opening publicly.
