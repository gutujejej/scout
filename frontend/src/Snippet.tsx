// The backend wraps matched words in [[ ]]. We split on those markers and
// render <mark> elements ourselves, so we never inject raw HTML from crawled
// pages into the DOM (that would be an XSS hole).
export default function Snippet({ text }: { text: string }) {
  const parts = text.split(/(\[\[|\]\])/);
  let inMatch = false;
  const out: JSX.Element[] = [];
  parts.forEach((part, i) => {
    if (part === "[[") inMatch = true;
    else if (part === "]]") inMatch = false;
    else if (part) out.push(inMatch ? <mark key={i}>{part}</mark> : <span key={i}>{part}</span>);
  });
  return <p className="snippet">{out}</p>;
}
