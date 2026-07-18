"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  ChatSource,
  ComparableDocument,
  askQuestion,
  compareDocuments,
  getDocuments,
  getSampleQuestions,
} from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
  error?: boolean;
  isComparison?: boolean;
}

function SourcesBlock({ sources }: { sources: ChatSource[] }) {
  return (
    <div className="mt-3 rounded-md border border-teal-200 bg-teal-50 p-3">
      <p className="text-xs font-semibold text-teal-800 mb-2">📄 Sources</p>
      <ul className="space-y-1">
        {sources.map((source) => (
          <li key={source.chunk_id} className="text-xs text-teal-900">
            {source.filename} — {source.citation_unit_type} {source.citation_unit_value}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Markdown({ content }: { content: string }) {
  return (
    <div className="text-sm leading-relaxed [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
      <ReactMarkdown
        components={{
          h1: (props) => <h1 className="text-base font-bold mt-3 mb-2" {...props} />,
          h2: (props) => <h2 className="text-sm font-bold mt-3 mb-1.5" {...props} />,
          h3: (props) => <h3 className="text-sm font-semibold mt-2 mb-1" {...props} />,
          p: (props) => <p className="mb-2" {...props} />,
          ul: (props) => <ul className="list-disc pl-5 mb-2 space-y-0.5" {...props} />,
          ol: (props) => <ol className="list-decimal pl-5 mb-2 space-y-0.5" {...props} />,
          strong: (props) => <strong className="font-semibold" {...props} />,
          code: (props) => (
            <code className="bg-slate-100 rounded px-1 py-0.5 text-xs" {...props} />
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

const CHAT_HISTORY_STORAGE_KEY = "betm_chat_history";

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [sampleQuestions, setSampleQuestions] = useState<string[]>([]);
  const [documents, setDocuments] = useState<ComparableDocument[]>([]);
  const [docIdA, setDocIdA] = useState("");
  const [docIdB, setDocIdB] = useState("");
  const [comparing, setComparing] = useState(false);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    getSampleQuestions().then((r) => setSampleQuestions(r.questions));
    getDocuments().then((r) => {
      setDocuments(r.documents);
      if (r.suggested_pair) {
        setDocIdA(r.suggested_pair.document_id_a);
        setDocIdB(r.suggested_pair.document_id_b);
      } else if (r.documents.length >= 2) {
        setDocIdA(r.documents[0].document_id);
        setDocIdB(r.documents[1].document_id);
      }
    });
  }, []);

  // Chat history survives navigating away (e.g. to the Pipeline page) and
  // back, and even a full page refresh, since it's a plain client-side
  // page component -- its state would otherwise reset to empty on every
  // remount. Loaded once on mount, then kept in sync on every change.
  useEffect(() => {
    const saved = window.localStorage.getItem(CHAT_HISTORY_STORAGE_KEY);
    if (saved) {
      try {
        setMessages(JSON.parse(saved));
      } catch {
        // ignore corrupt/old-shape storage, just start fresh
      }
    }
    setHistoryLoaded(true);
  }, []);

  useEffect(() => {
    if (!historyLoaded) return; // don't overwrite storage before it's been read
    window.localStorage.setItem(CHAT_HISTORY_STORAGE_KEY, JSON.stringify(messages));
  }, [messages, historyLoaded]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, comparing]);

  async function sendQuestion(question: string) {
    if (!question.trim() || loading) return;
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setInput("");
    setLoading(true);
    try {
      const result = await askQuestion(question);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.answer, sources: result.sources },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: err instanceof Error ? err.message : String(err),
          error: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function handleCompare() {
    if (!docIdA || !docIdB || comparing) return;
    setComparing(true);
    try {
      const result = await compareDocuments(docIdA, docIdB);
      const header = `**Comparing:** ${result.document_a.filename} (${result.document_a.date_posted ?? "date unknown"}) **vs.** ${result.document_b.filename} (${result.document_b.date_posted ?? "date unknown"})\n\n`;
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: header + result.comparison, isComparison: true },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: err instanceof Error ? err.message : String(err),
          error: true,
        },
      ]);
    } finally {
      setComparing(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    sendQuestion(input);
  }

  return (
    <div className="flex flex-col h-[calc(100vh-140px)]">
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <p className="text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wide">
          Compare Documents
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={docIdA}
            onChange={(e) => setDocIdA(e.target.value)}
            className="flex-1 min-w-[200px] rounded-md border border-slate-300 px-2 py-1.5 text-sm"
          >
            {documents.map((doc) => (
              <option key={doc.document_id} value={doc.document_id}>
                {doc.filename}
              </option>
            ))}
          </select>
          <span className="text-xs text-slate-400">vs.</span>
          <select
            value={docIdB}
            onChange={(e) => setDocIdB(e.target.value)}
            className="flex-1 min-w-[200px] rounded-md border border-slate-300 px-2 py-1.5 text-sm"
          >
            {documents.map((doc) => (
              <option key={doc.document_id} value={doc.document_id}>
                {doc.filename}
              </option>
            ))}
          </select>
          <button
            onClick={handleCompare}
            disabled={comparing || !docIdA || !docIdB}
            className="px-4 py-1.5 rounded-md bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors"
          >
            {comparing ? "Comparing…" : "Compare"}
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto space-y-4 pb-4">
        {messages.length === 0 && (
          <div className="text-center py-12">
            <p className="text-slate-500 mb-4">
              Ask a question about the March 2026 DSP VI auction documents.
            </p>
            {sampleQuestions.length > 0 && (
              <div className="flex flex-col items-center gap-2">
                {sampleQuestions.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendQuestion(q)}
                    className="text-sm text-left px-4 py-2 rounded-full border border-slate-300 text-slate-700 hover:border-teal-500 hover:text-teal-700 transition-colors"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {messages.map((message, index) => (
          <div key={index} className={message.role === "user" ? "flex justify-end" : ""}>
            <div
              className={
                message.role === "user"
                  ? "max-w-xl rounded-lg bg-slate-900 text-white px-4 py-2 text-sm"
                  : `max-w-2xl rounded-lg border p-4 ${
                      message.error
                        ? "border-rose-300 bg-rose-50 text-rose-800"
                        : message.isComparison
                          ? "border-amber-200 bg-amber-50"
                          : "border-slate-200 bg-white"
                    }`
              }
            >
              {message.role === "user" ? (
                <p className="whitespace-pre-wrap">{message.content}</p>
              ) : (
                <Markdown content={message.content} />
              )}
              {message.sources && message.sources.length > 0 && (
                <SourcesBlock sources={message.sources} />
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="max-w-2xl rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-500">
            Searching documents…
          </div>
        )}
        {comparing && (
          <div className="max-w-2xl rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-700">
            Comparing documents…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2 pt-4 border-t border-slate-200">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question about auction documentation..."
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
        />
        <button
          type="submit"
          disabled={loading}
          className="px-4 py-2 rounded-md bg-teal-600 text-white text-sm font-medium hover:bg-teal-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors"
        >
          Send
        </button>
      </form>
    </div>
  );
}
