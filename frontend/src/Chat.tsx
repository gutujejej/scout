import { useEffect, useRef, useState } from "react";
import { askStream, Source } from "./api";
import Markdown from "./Markdown";

type Msg = { role: "user" | "assistant"; content: string; sources?: Source[] };
type Chat = { id: string; title: string; messages: Msg[] };

const KEY = "scout.chats.v1";
const SUGGESTIONS = [
  "What is the attention mechanism?",
  "How do transformers work?",
  "What is backpropagation?",
  "What is a neural network?",
];

const uid = () => Math.random().toString(36).slice(2, 10);

function load(): Chat[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "[]");
  } catch {
    return [];
  }
}

export default function ChatView() {
  const [chats, setChats] = useState<Chat[]>(load);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const active = chats.find((c) => c.id === activeId) ?? null;

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(chats));
    } catch {}
  }, [chats]);

  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [chats, activeId]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    const id = activeId ?? uid();
    const userMsg: Msg = { role: "user", content: q };
    const botMsg: Msg = { role: "assistant", content: "", sources: [] };

    setChats((prev) => {
      const base = prev.some((c) => c.id === id)
        ? prev
        : [{ id, title: q.slice(0, 40), messages: [] }, ...prev];
      return base.map((c) =>
        c.id === id ? { ...c, messages: [...c.messages, userMsg, botMsg] } : c
      );
    });
    setActiveId(id);
    setInput("");
    if (inputRef.current) inputRef.current.style.height = "auto";

    const patchLast = (fn: (m: Msg) => Msg) =>
      setChats((prev) =>
        prev.map((c) =>
          c.id !== id
            ? c
            : { ...c, messages: c.messages.map((m, i) => (i === c.messages.length - 1 ? fn(m) : m)) }
        )
      );

    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    try {
      await askStream(
        q,
        {
          onSources: (sources) => patchLast((m) => ({ ...m, sources })),
          onToken: (t) => patchLast((m) => ({ ...m, content: m.content + t })),
        },
        controller.signal
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        patchLast((m) => ({
          ...m,
          content: m.content || "I can't reach the server right now. Check that the backend is running, then try again.",
        }));
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  function newChat() {
    abortRef.current?.abort();
    setActiveId(null);
    setDrawer(false);
    inputRef.current?.focus();
  }

  function removeChat(id: string) {
    setChats((prev) => prev.filter((c) => c.id !== id));
    if (id === activeId) setActiveId(null);
  }

  const touch = typeof window !== "undefined" && window.matchMedia("(pointer: coarse)").matches;

  return (
    <div className="chat-layout">
      <aside className={drawer ? "sidebar open" : "sidebar"}>
        <button className="newchat" onClick={newChat}>New chat</button>
        <ul className="history">
          {chats.map((c) => (
            <li key={c.id} className={c.id === activeId ? "current" : ""}>
              <button className="hist-title" onClick={() => { setActiveId(c.id); setDrawer(false); }}>
                {c.title}
              </button>
              <button className="hist-del" aria-label={`Delete chat ${c.title}`} onClick={() => removeChat(c.id)}>
                ×
              </button>
            </li>
          ))}
          {chats.length === 0 && <li className="hist-empty">Your chats appear here.</li>}
        </ul>
      </aside>
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}

      <section className="chat-main">
        <button className="menu" onClick={() => setDrawer(true)} aria-label="Open chat history">
          History
        </button>

        <div className="thread">
          {!active && (
            <div className="welcome">
              <h2>What do you want to find?</h2>
              <p>I answer from the pages in my index and show where each answer came from.</p>
              <div className="chips">
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="chip" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}

          {active?.messages.map((m, i) => {
            const last = i === active.messages.length - 1;
            return m.role === "user" ? (
              <div key={i} className="msg user"><p>{m.content}</p></div>
            ) : (
              <div key={i} className="msg bot">
                {m.content ? (
                  <Markdown text={m.content} sources={m.sources ?? []} />
                ) : (
                  <p className="thinking">{busy && last ? "Searching the index…" : "Stopped."}</p>
                )}
                {m.sources && m.sources.length > 0 && !(busy && last) && (
                  <div className="sources">
                    {m.sources.map((s) => (
                      <a key={s.n} href={s.url} target="_blank" rel="noopener noreferrer">
                        <b>{s.n}</b> {s.title}
                        <span>{s.domain}</span>
                      </a>
                    ))}
                  </div>
                )}
                {m.content && !(busy && last) && (
                  <button className="copy" onClick={() => navigator.clipboard?.writeText(m.content)}>
                    Copy
                  </button>
                )}
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        <div className="composer-wrap">
          <form
            className="composer"
            onSubmit={(e) => { e.preventDefault(); send(input); }}
          >
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              placeholder="Ask anything"
              aria-label="Message"
              onChange={(e) => {
                setInput(e.target.value);
                e.target.style.height = "auto";
                e.target.style.height = Math.min(e.target.scrollHeight, 160) + "px";
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !touch) {
                  e.preventDefault();
                  send(input);
                }
              }}
            />
            {busy ? (
              <button type="button" onClick={() => abortRef.current?.abort()}>Stop</button>
            ) : (
              <button type="submit" disabled={!input.trim()}>Send</button>
            )}
          </form>
          <p className="fine">Answers quote pages from Scout's index and can be incomplete. Check the sources.</p>
        </div>
      </section>
    </div>
  );
}
