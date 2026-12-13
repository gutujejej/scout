import { useEffect, useState } from "react";
import { getStats, searchPages, Result, Stats } from "./api";
import Snippet from "./Snippet";

export default function App() {
  const [q, setQ] = useState("");
  const [asked, setAsked] = useState("");
  const [results, setResults] = useState<Result[] | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    getStats().then(setStats).catch(() => {});
  }, []);

  async function run(query: string, nextPage = 1) {
    const trimmed = query.trim();
    if (!trimmed) return;
    setLoading(true);
    setError("");
    try {
      const r = await searchPages(trimmed, nextPage);
      setResults(r);
      setAsked(trimmed);
      setPage(nextPage);
    } catch (e) {
      setError("Can't reach the search server. Check that the backend is running.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className={results ? "app has-results" : "app"}>
      <header className="top">
        <h1 className="brand">Scout</h1>
        <form
          className="searchbar"
          onSubmit={(e) => {
            e.preventDefault();
            run(q);
          }}
        >
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search the index"
            aria-label="Search"
            autoFocus
          />
          <button type="submit" disabled={loading}>
            {loading ? "Searching" : "Search"}
          </button>
        </form>
        {stats && !results && (
          <p className="stats">
            {stats.pages.toLocaleString()} pages from {stats.domains.toLocaleString()} sites indexed
          </p>
        )}
      </header>

      {error && <p className="notice error">{error}</p>}

      {results && results.length === 0 && !error && (
        <p className="notice">
          No pages match "{asked}". Try fewer or different words, or crawl more pages.
        </p>
      )}

      <ol className="results">
        {results?.map((r) => (
          <li key={r.url}>
            <span className="domain">{r.domain}</span>
            <a href={r.url} target="_blank" rel="noopener noreferrer">
              {r.title}
            </a>
            <Snippet text={r.snippet} />
          </li>
        ))}
      </ol>

      {results && (results.length === 10 || page > 1) && (
        <nav className="pager">
          <button disabled={page === 1 || loading} onClick={() => run(asked, page - 1)}>
            Previous
          </button>
          <span>Page {page}</span>
          <button disabled={results.length < 10 || loading} onClick={() => run(asked, page + 1)}>
            Next
          </button>
        </nav>
      )}
    </main>
  );
}
