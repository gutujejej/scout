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

export type Source = { n: number; url: string; title: string; domain: string };

// Reads the server's streamed answer (Server-Sent Events) piece by piece.
export async function askStream(
  question: string,
  handlers: { onSources: (s: Source[]) => void; onToken: (t: string) => void },
  signal: AbortSignal
) {
  const res = await fetch(`${API}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`Ask failed (${res.status})`);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (!data) continue;
      const parsed = JSON.parse(data);
      if (event === "sources") handlers.onSources(parsed);
      else if (event === "token") handlers.onToken(parsed);
    }
  }
}
