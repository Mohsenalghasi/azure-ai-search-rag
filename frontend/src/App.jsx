import { useState } from "react";

function MessageBubble({ role, content, sources }) {
  const isUser = role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-4`}>
      <div
        className={`max-w-[80%] rounded-2xl p-4 shadow-lg ${
          isUser
            ? "bg-blue-600 text-white rounded-br-sm"
            : "bg-zinc-800 text-zinc-100 border border-zinc-700 rounded-bl-sm"
        }`}
      >
        <div className="whitespace-pre-wrap text-sm leading-relaxed">
          {content}
        </div>

        {!isUser && sources && sources.length > 0 && (
          <div className="mt-3 border-t border-zinc-700/60 pt-2 text-xs text-zinc-400">
            <div className="font-medium text-zinc-300 mb-1">
              Sources / context:
            </div>
            <ul className="list-disc pl-4 space-y-1">
              {sources.map((src, idx) => (
                <li key={idx}>
                  <span className="text-zinc-200">{src.title}</span>{" "}
                  <span className="text-zinc-500">
                    ({src.confidence ?? "relevant"})
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

function ChatInput({ onSend, loading }) {
  const [value, setValue] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    const question = value.trim();
    if (!question || loading) return;
    onSend(question);
    setValue("");
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-center gap-3 bg-zinc-800 border border-zinc-700 rounded-2xl p-3"
    >
      <input
        className="flex-1 bg-transparent text-zinc-100 text-sm outline-none placeholder-zinc-500"
        placeholder="Ask about engineering procedures, safety rules, transfer limits..."
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <button
        type="submit"
        disabled={loading}
        className={`text-sm font-semibold px-4 py-2 rounded-xl shadow ${
          loading
            ? "bg-zinc-700 text-zinc-500 cursor-not-allowed"
            : "bg-blue-600 hover:bg-blue-500 text-white"
        }`}
      >
        {loading ? "Thinking..." : "Ask"}
      </button>
    </form>
  );
}

export default function App() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hi, I'm your Engineering Insight Assistant. Ask me about SOPs, safety limits, tank ullage rules, jetty transfer rates, etc.",
      sources: [],
    },
  ]);

  const [loading, setLoading] = useState(false);

  async function sendQuestion(questionText) {
    // 1. Add user's message to chat
    const userMessage = { role: "user", content: questionText };
    setMessages((prev) => [...prev, userMessage]);
    setLoading(true);

    try {
      // 2. Call backend API
      const res = await fetch("http://127.0.0.1:8000/api/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ question: questionText }),
      });

      if (!res.ok) {
        throw new Error(`Backend error: ${res.status}`);
      }

      const data = await res.json();
      // data.answer is a string
      // data.sources is [{ source, page, score, text_preview }, ...]

      // 3. Shape data for UI
      const assistantMessage = {
        role: "assistant",
        content: data.answer,
        sources: data.sources.map((src) => ({
          title: `${src.source} (p${src.page ?? "?"})`,
          confidence: src.score
            ? `score ${src.score.toFixed(2)}`
            : "relevant",
        })),
      };

      // 4. Add assistant message to chat
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      console.error(err);

      const errorMessage = {
        role: "assistant",
        content:
          "I tried to call the backend API but something went wrong. Make sure the RAG backend is running on 127.0.0.1:8000.",
        sources: [],
      };

      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen w-full flex items-center justify-center p-4 bg-zinc-900 text-zinc-100">
      <div className="w-full max-w-3xl flex flex-col gap-4">
        {/* Header / Status bar */}
        <header className="bg-zinc-800 border border-zinc-700 rounded-2xl p-4 shadow-xl">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-lg font-semibold text-zinc-100">
                Engineering Insight Assistant
              </h1>
              <p className="text-xs text-zinc-400">
                Secure RAG · Azure Cognitive Search · protoguide-westus2-srch
              </p>
            </div>
            <div className="text-[10px] leading-tight text-right text-zinc-500">
              <div>env: dev</div>
              <div>status: online</div>
            </div>
          </div>
        </header>

        {/* Chat window */}
        <main className="bg-zinc-800 border border-zinc-700 rounded-2xl p-4 shadow-xl h-[60vh] overflow-y-auto">
          {messages.map((m, idx) => (
            <MessageBubble key={idx} {...m} />
          ))}

          {loading && (
            <div className="text-xs text-zinc-500 animate-pulse">
              Generating answer…
            </div>
          )}
        </main>

        {/* Input bar */}
        <ChatInput onSend={sendQuestion} loading={loading} />
      </div>
    </div>
  );
}
