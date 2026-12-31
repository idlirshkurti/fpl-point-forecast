import { useState, type FormEvent } from "react";
import { streamChat } from "./api";

type Message = { role: "user" | "assistant"; content: string };

function newThreadId() {
  return crypto.randomUUID();
}

export default function App() {
  const [threadId, setThreadId] = useState(newThreadId);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || busy) return;

    setDraft("");
    setError(null);
    setMessages((current) => [...current, { role: "user", content: message }, { role: "assistant", content: "" }]);
    setBusy(true);
    try {
      await streamChat({ thread_id: threadId, message }, (chunk) => {
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          if (last?.role === "assistant") next[next.length - 1] = { ...last, content: last.content + chunk };
          return next;
        });
      });
    } catch (cause) {
      const detail = cause instanceof Error ? cause.message : "Unexpected error";
      setError(`${detail}. Check that the FastAPI backend is running and VITE_AGENT_API_BASE_URL is configured.`);
      setMessages((current) => current.at(-1)?.content ? current : current.slice(0, -1));
    } finally {
      setBusy(false);
    }
  }

  function startNewChat() {
    if (busy) return;
    setThreadId(newThreadId());
    setMessages([]);
    setError(null);
  }

  return (
    <main className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">⚽</span><span>FPL Assistant</span></div>
        <button className="new-chat" onClick={startNewChat}>＋ New chat</button>
        <div className="sidebar-note">Your personal Fantasy Premier League workspace.</div>
        <div className="sidebar-footer">Conversation checkpoints are managed by the agent backend.</div>
      </aside>
      <section className="chat-panel">
        <header className="topbar"><span className="mobile-brand">⚽ FPL Assistant</span><span className="status"><i /> Agent workspace</span></header>
        <div className="conversation">
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="welcome-icon">⚽</div>
              <p className="eyebrow">YOUR FPL CO-PILOT</p>
              <h1>Make your next move count.</h1>
              <p>Ask about players, fixtures, form or your team. The assistant will use the FPL data tools connected to the backend.</p>
              <div className="suggestions">
                {["Who has the best fixtures next gameweek?", "Compare the recent form of two players", "Help me think through my next transfer"].map((item) => (
                  <button key={item} onClick={() => setDraft(item)}>{item}<span>↗</span></button>
                ))}
              </div>
            </div>
          ) : (
            <div className="messages">
              {messages.map((message, index) => (
                <article className={`message ${message.role}`} key={`${index}-${message.role}`}>
                  <div className="avatar">{message.role === "user" ? "You" : "⚽"}</div>
                  <div className="message-content">{message.content || (busy && message.role === "assistant" ? <span className="typing">Thinking…</span> : null)}</div>
                </article>
              ))}
            </div>
          )}
          {error && <div className="error" role="alert">{error}</div>}
        </div>
        <form className="composer" onSubmit={sendMessage}>
          <label className="sr-only" htmlFor="prompt">Message the FPL assistant</label>
          <textarea id="prompt" rows={1} value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Ask anything about your FPL team…" onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} />
          <button type="submit" disabled={!draft.trim() || busy} aria-label="Send message">↑</button>
        </form>
        <p className="disclaimer">FPL insights are decision support, not guaranteed points.</p>
      </section>
    </main>
  );
}
