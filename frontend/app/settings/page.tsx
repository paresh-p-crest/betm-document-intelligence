"use client";

import { FormEvent, useEffect, useState } from "react";
import { SettingsResponse, getSettings, updateSettings } from "@/lib/api";

function SetBadge({ isSet }: { isSet: boolean }) {
  return (
    <span
      className={`text-xs font-medium px-2 py-0.5 rounded-full ${
        isSet ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-500"
      }`}
    >
      {isSet ? "SET" : "NOT SET"}
    </span>
  );
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [awsRegion, setAwsRegion] = useState("");
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");
  const [sessionToken, setSessionToken] = useState("");
  const [rawBucket, setRawBucket] = useState("");
  const [vectorsBucket, setVectorsBucket] = useState("");
  const [vectorsIndex, setVectorsIndex] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [testMode, setTestMode] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  function load() {
    getSettings().then((s) => {
      setSettings(s);
      setAwsRegion(s.aws_region);
      setRawBucket(s.s3_raw_bucket_name);
      setVectorsBucket(s.s3_vectors_bucket_name);
      setVectorsIndex(s.s3_vectors_index_name);
      setSourceUrl(s.source_documents_url);
      setTestMode(s.test_mode);
    });
  }

  useEffect(load, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      const result = await updateSettings({
        aws_region: awsRegion,
        // Secret fields only sent if the user actually typed something --
        // leaving them blank keeps whatever's already saved.
        aws_access_key_id: accessKeyId || undefined,
        aws_secret_access_key: secretAccessKey || undefined,
        aws_session_token: sessionToken || undefined,
        s3_raw_bucket_name: rawBucket,
        s3_vectors_bucket_name: vectorsBucket,
        s3_vectors_index_name: vectorsIndex,
        source_documents_url: sourceUrl,
        test_mode: testMode,
      });
      setMessage({
        text: `Saved (${result.updated_keys.join(", ")}). Takes effect on your next request — no restart needed.`,
      });
      setAccessKeyId("");
      setSecretAccessKey("");
      setSessionToken("");
      load();
    } catch (err) {
      setMessage({ text: err instanceof Error ? err.message : String(err), error: true });
    } finally {
      setSaving(false);
    }
  }

  if (!settings) {
    return <p className="text-sm text-slate-500">Loading settings…</p>;
  }

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Settings</h1>
        <p className="text-sm text-slate-500 mt-1">
          Reads from and writes straight to the backend&apos;s <code>.env</code> file. Secret
          fields never round-trip back into this page — only whether they&apos;re set.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
            AWS Credentials
          </h2>

          <label className="block">
            <span className="text-sm font-medium text-slate-700">AWS Region</span>
            <input
              type="text"
              value={awsRegion}
              onChange={(e) => setAwsRegion(e.target.value)}
              placeholder="us-east-1"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>

          <label className="block">
            <span className="text-sm font-medium text-slate-700 flex items-center gap-2">
              AWS Access Key ID <SetBadge isSet={settings.aws_access_key_id_set} />
            </span>
            <input
              type="text"
              value={accessKeyId}
              onChange={(e) => setAccessKeyId(e.target.value)}
              placeholder={settings.aws_access_key_id_set ? "•••••••• (leave blank to keep)" : "AKIA..."}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>

          <label className="block">
            <span className="text-sm font-medium text-slate-700 flex items-center gap-2">
              AWS Secret Access Key <SetBadge isSet={settings.aws_secret_access_key_set} />
            </span>
            <input
              type="password"
              value={secretAccessKey}
              onChange={(e) => setSecretAccessKey(e.target.value)}
              placeholder={settings.aws_secret_access_key_set ? "•••••••• (leave blank to keep)" : ""}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>

          <label className="block">
            <span className="text-sm font-medium text-slate-700 flex items-center gap-2">
              AWS Session Token <SetBadge isSet={settings.aws_session_token_set} />
              <span className="text-xs text-slate-400 font-normal">(only needed for temporary/SSO credentials)</span>
            </span>
            <textarea
              value={sessionToken}
              onChange={(e) => setSessionToken(e.target.value)}
              placeholder={settings.aws_session_token_set ? "•••••••• (leave blank to keep)" : ""}
              rows={3}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>
        </section>

        <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
            S3 / S3 Vectors
          </h2>
          <label className="block">
            <span className="text-sm font-medium text-slate-700">Raw files bucket</span>
            <input
              type="text"
              value={rawBucket}
              onChange={(e) => setRawBucket(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium text-slate-700">S3 Vectors bucket</span>
            <input
              type="text"
              value={vectorsBucket}
              onChange={(e) => setVectorsBucket(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium text-slate-700">S3 Vectors index</span>
            <input
              type="text"
              value={vectorsIndex}
              onChange={(e) => setVectorsIndex(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>
        </section>

        <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
            Scraping
          </h2>
          <label className="block">
            <span className="text-sm font-medium text-slate-700">Source documents URL</span>
            <input
              type="text"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={testMode}
              onChange={(e) => setTestMode(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
            />
            <span className="text-sm font-medium text-slate-700">
              TEST_MODE — cap a fresh scrape to ~5 fast, non-audio documents
            </span>
          </label>
        </section>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-md bg-teal-600 text-white text-sm font-medium hover:bg-teal-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors"
          >
            {saving ? "Saving…" : "Save Settings"}
          </button>
          {message && (
            <span className={`text-sm ${message.error ? "text-rose-600" : "text-emerald-700"}`}>
              {message.text}
            </span>
          )}
        </div>
      </form>
    </div>
  );
}
