"use client";

import { useEffect, useRef, useState } from "react";
import {
  ConfigResponse,
  PipelineStage,
  getConfig,
  getPipelineStatus,
  runPipeline,
} from "@/lib/api";

const POLL_INTERVAL_MS = 2000;

const STATUS_STYLES: Record<string, string> = {
  pending: "bg-slate-200 text-slate-500",
  running: "bg-amber-100 text-amber-700 animate-pulse",
  done: "bg-emerald-100 text-emerald-700",
  error: "bg-rose-100 text-rose-700",
};

const STATUS_ICON: Record<string, string> = {
  pending: "○",
  running: "↻",
  done: "✓",
  error: "✗",
};

export default function PipelinePage() {
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [urls, setUrls] = useState<string[]>([""]);
  const [stages, setStages] = useState<PipelineStage[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    getConfig().then((c) => {
      setConfig(c);
      setUrls([c.default_url]);
    });
    getPipelineStatus().then((s) => {
      setStages(s.stages);
      setRunning(s.running);
      if (s.running) startPolling();
    });
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function startPolling() {
    if (pollRef.current) return;
    pollRef.current = setInterval(async () => {
      const status = await getPipelineStatus();
      setStages(status.stages);
      setRunning(status.running);
      if (!status.running && pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    }, POLL_INTERVAL_MS);
  }

  function updateUrl(index: number, value: string) {
    setUrls((prev) => prev.map((u, i) => (i === index ? value : u)));
  }

  function addUrl() {
    setUrls((prev) => [...prev, ""]);
  }

  function removeUrl(index: number) {
    setUrls((prev) => prev.filter((_, i) => i !== index));
  }

  async function handleRun() {
    setError(null);
    const cleanUrls = urls.map((u) => u.trim()).filter(Boolean);
    if (cleanUrls.length === 0) {
      setError("Add at least one URL first.");
      return;
    }
    try {
      await runPipeline(cleanUrls);
      setRunning(true);
      startPolling();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="space-y-8">
      <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <h1 className="text-xl font-semibold">Source Documents</h1>
          {config && (
            <span
              className={`text-xs font-medium px-2.5 py-1 rounded-full ${
                config.test_mode
                  ? "bg-amber-100 text-amber-700"
                  : "bg-slate-100 text-slate-600"
              }`}
            >
              TEST_MODE: {config.test_mode ? "ON — ~5 docs, fast" : "OFF — full corpus"}
            </span>
          )}
        </div>

        <div className="space-y-2">
          {urls.map((url, index) => (
            <div key={index} className="flex gap-2">
              <input
                type="text"
                value={url}
                onChange={(e) => updateUrl(index, e.target.value)}
                placeholder="https://..."
                className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              {urls.length > 1 && (
                <button
                  onClick={() => removeUrl(index)}
                  className="px-3 py-2 text-sm text-slate-500 hover:text-rose-600"
                  aria-label="Remove URL"
                >
                  Remove
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="mt-4 flex items-center gap-3">
          <button
            onClick={addUrl}
            className="text-sm font-medium text-teal-700 hover:text-teal-900"
          >
            + Add URL
          </button>
          <div className="flex-1" />
          <button
            onClick={handleRun}
            disabled={running}
            className="px-4 py-2 rounded-md bg-teal-600 text-white text-sm font-medium hover:bg-teal-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors"
          >
            {running ? "Running…" : "Run Pipeline"}
          </button>
        </div>
        {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}
      </section>

      <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">Pipeline Progress</h2>
        {stages.length === 0 ? (
          <p className="text-sm text-slate-500">
            No run yet — click &quot;Run Pipeline&quot; above to start.
          </p>
        ) : (
          <ol className="space-y-2">
            {stages.map((stage) => (
              <li
                key={stage.stage}
                className="flex items-start gap-3 py-2 border-b border-slate-100 last:border-0"
              >
                <span
                  className={`flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold ${STATUS_STYLES[stage.status]}`}
                >
                  {STATUS_ICON[stage.status]}
                </span>
                <div>
                  <p className="text-sm font-medium">{stage.label}</p>
                  {stage.detail && (
                    <p className="text-xs text-slate-500">{stage.detail}</p>
                  )}
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
