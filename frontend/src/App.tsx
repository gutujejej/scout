import { useState } from "react";
import ChatView from "./Chat";
import SearchView from "./SearchView";

export default function App() {
  const [mode, setMode] = useState<"chat" | "search">("chat");
  return (
    <div className="shell">
      <header className="bar">
        <span className="logo">Scout</span>
        <nav className="tabs" aria-label="Mode">
          <button className={mode === "chat" ? "on" : ""} onClick={() => setMode("chat")}>Ask</button>
          <button className={mode === "search" ? "on" : ""} onClick={() => setMode("search")}>Search</button>
        </nav>
      </header>
      {mode === "chat" ? <ChatView /> : <SearchView />}
    </div>
  );
}
