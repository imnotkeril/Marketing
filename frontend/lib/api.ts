import { readApiError } from "@/lib/api-errors";
import { getApiBase } from "@/lib/api-base";
import { getStoredApexApiKey } from "@/lib/api-key-storage";
import { CLIENT_LLM_HEADER, getStoredLlmKey, type LlmProviderSlot } from "@/lib/llm-key-storage";

const LLM_SLOTS: LlmProviderSlot[] = ["openai", "anthropic", "perplexity", "xai"];

export function apiHeaders(json = true): HeadersInit {
  const envKey = process.env.NEXT_PUBLIC_APEX_API_KEY;
  const stored = getStoredApexApiKey();
  const key = stored || envKey;
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  if (key) h["X-API-Key"] = key;
  for (const slot of LLM_SLOTS) {
    const v = getStoredLlmKey(slot);
    if (v) h[CLIENT_LLM_HEADER[slot]] = v;
  }
  return h;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${getApiBase()}${path}`, {
    method: "POST",
    headers: apiHeaders(true),
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await readApiError(r));
  return r.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  const r = await fetch(`${getApiBase()}${path}`, { headers: apiHeaders(false) });
  if (!r.ok) throw new Error(await readApiError(r));
  return r.json() as Promise<T>;
}

export async function apiPostEmpty<T = Record<string, unknown>>(path: string): Promise<T> {
  const r = await fetch(`${getApiBase()}${path}`, {
    method: "POST",
    headers: apiHeaders(true),
    body: "{}",
  });
  if (!r.ok) throw new Error(await readApiError(r));
  return r.json() as Promise<T>;
}

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${getApiBase()}${path}`, {
    method: "PUT",
    headers: apiHeaders(true),
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await readApiError(r));
  if (r.status === 204 || r.headers.get("content-length") === "0") return {} as T;
  return r.json() as Promise<T>;
}

export async function apiDelete(path: string): Promise<void> {
  const r = await fetch(`${getApiBase()}${path}`, {
    method: "DELETE",
    headers: apiHeaders(false),
  });
  if (!r.ok) throw new Error(await readApiError(r));
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${getApiBase()}${path}`, {
    method: "PATCH",
    headers: apiHeaders(true),
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await readApiError(r));
  if (r.status === 204 || r.headers.get("content-length") === "0") return {} as T;
  return r.json() as Promise<T>;
}

/** @deprecated use getApiBase() from @/lib/api-base */
export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
