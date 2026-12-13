import { Source } from "./api";

// A tiny, safe renderer: paragraphs, "- " lists, **bold**, and [n] citations.
// It builds React elements (never raw HTML), so crawled text cannot inject code.
function Inline({ text, sources }: { text: string; sources: Source[] }) {
  const parts = text.split(/(\*\*[^*]+\*\*|\[\d+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        if (/^\*\*[^*]+\*\*$/.test(p)) return <strong key={i}>{p.slice(2, -2)}</strong>;
        const m = /^\[(\d+)\]$/.exec(p);
        if (m) {
          const s = sources.find((x) => x.n === Number(m[1]));
          if (s)
            return (
              <a key={i} className="cite" href={s.url} target="_blank"
                 rel="noopener noreferrer" title={s.title}>
                {m[1]}
              </a>
            );
        }
        return <span key={i}>{p}</span>;
      })}
    </>
  );
}

export default function Markdown({ text, sources }: { text: string; sources: Source[] }) {
  return (
    <>
      {text.split(/\n{2,}/).map((block, i) => {
        const lines = block.split("\n");
        if (lines.every((l) => l.startsWith("- ")))
          return (
            <ul key={i}>
              {lines.map((l, j) => (
                <li key={j}><Inline text={l.slice(2)} sources={sources} /></li>
              ))}
            </ul>
          );
        return <p key={i}><Inline text={block} sources={sources} /></p>;
      })}
    </>
  );
}
