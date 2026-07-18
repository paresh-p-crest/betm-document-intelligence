// Thin fetch wrappers around the FastAPI backend (see backend/main.py).
// Reads the backend URL from NEXT_PUBLIC_API_BASE_URL (set this in
// frontend/.env.local or your hosting provider's env config when the
// frontend and backend are deployed separately, e.g. Vercel + Render) --
// defaults to localhost:8000 for local dev.

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export type StageStatus = "pending" | "running" | "done" | "error";

export interface PipelineStage {
  stage: string;
  label: string;
  status: StageStatus;
  detail: string | null;
}

export interface PipelineStatusResponse {
  stages: PipelineStage[];
  running: boolean;
}

export interface ChatSource {
  chunk_id: string;
  filename: string;
  citation_unit_type: string;
  citation_unit_value: string;
  distance: number;
}

export interface ChatResponse {
  answer: string;
  sources: ChatSource[];
}

export interface ConfigResponse {
  test_mode: boolean;
  default_url: string;
}

export interface ComparableDocument {
  document_id: string;
  filename: string;
  date_posted: string | null;
}

export interface DocumentsResponse {
  documents: ComparableDocument[];
  suggested_pair: { document_id_a: string; document_id_b: string } | null;
}

export interface CompareResponse {
  comparison: string;
  document_a: ComparableDocument;
  document_b: ComparableDocument;
}

export interface SettingsResponse {
  aws_region: string;
  aws_access_key_id_set: boolean;
  aws_secret_access_key_set: boolean;
  aws_session_token_set: boolean;
  s3_raw_bucket_name: string;
  s3_vectors_bucket_name: string;
  s3_vectors_index_name: string;
  source_documents_url: string;
  test_mode: boolean;
}

export interface SettingsUpdate {
  aws_region?: string;
  aws_access_key_id?: string;
  aws_secret_access_key?: string;
  aws_session_token?: string;
  s3_raw_bucket_name?: string;
  s3_vectors_bucket_name?: string;
  s3_vectors_index_name?: string;
  source_documents_url?: string;
  test_mode?: boolean;
}

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request to ${path} failed (${response.status})`);
  }
  return response.json();
}

export function getConfig(): Promise<ConfigResponse> {
  return apiFetch("/api/config");
}

export function getSampleQuestions(): Promise<{ questions: string[] }> {
  return apiFetch("/api/sample-questions");
}

export function runPipeline(urls: string[]): Promise<{ status: string }> {
  return apiFetch("/api/pipeline/run", {
    method: "POST",
    body: JSON.stringify({ urls }),
  });
}

export function getPipelineStatus(): Promise<PipelineStatusResponse> {
  return apiFetch("/api/pipeline/status");
}

export function askQuestion(question: string): Promise<ChatResponse> {
  return apiFetch("/api/chat", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function getDocuments(): Promise<DocumentsResponse> {
  return apiFetch("/api/documents");
}

export function compareDocuments(
  documentIdA: string,
  documentIdB: string
): Promise<CompareResponse> {
  return apiFetch("/api/compare", {
    method: "POST",
    body: JSON.stringify({ document_id_a: documentIdA, document_id_b: documentIdB }),
  });
}

export function getSettings(): Promise<SettingsResponse> {
  return apiFetch("/api/settings");
}

export function updateSettings(
  update: SettingsUpdate
): Promise<{ status: string; updated_keys: string[] }> {
  return apiFetch("/api/settings", {
    method: "POST",
    body: JSON.stringify(update),
  });
}
