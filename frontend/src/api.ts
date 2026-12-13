const API = (import.meta.env.VITE_API_URL as string) || "http://localhost:8000";

export type Result = {
  url: string;
  domain: string;
  title: string;
  snippet: string; // matched words are wrapped like [[this]]
  score: number;
};

export type Stats = { pages: number; domains: number };

export async function searchPages(q: string, page = 1): Promise<Result[]> {
  const res = await fetch(`${API}/search?q=${encodeURIComponent(q)}&page=${page}`);
  if (!res.ok) throw new Error(`Search failed (${res.status})`);
  const data = await res.json();
  return data.results;
}

export async function getStats(): Promise<Stats> {
  const res = await fetch(`${API}/stats`);
  if (!res.ok) throw new Error("Could not load stats");
  return res.json();
}
