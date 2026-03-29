"use client";

import { useCallback, useEffect, useState } from "react";
import { getApiBase, setStoredApiBase } from "@/lib/api-base";
import { getStoredApexApiKey, setStoredApexApiKey } from "@/lib/api-key-storage";
import { apiHeaders, apiPost } from "@/lib/api";
import { getStoredLlmKey, setStoredLlmKey } from "@/lib/llm-key-storage";

type PublicSettings = {
  allow_runtime_llm_keys: boolean;
  allow_client_llm_headers: boolean;
  apex_gate_enabled: boolean;
};

async function fetchPublicSettings(base: string): Promise<PublicSettings | null> {
  try {
    const r = await fetch(`${base}/api/settings/public`, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as PublicSettings;
  } catch {
    return null;
  }
}

export function ApiConnectionPanel() {
  const [open, setOpen] = useState(false);
  const [apiBase, setApiBase] = useState("");
  const [apexKey, setApexKey] = useState("");
  const [pub, setPub] = useState<PublicSettings | null>(null);
  const [openai, setOpenai] = useState("");
  const [anthropic, setAnthropic] = useState("");
  const [perplexity, setPerplexity] = useState("");
  const [xai, setXai] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refreshLocal = useCallback(() => {
    if (typeof window === "undefined") return;
    setApiBase(getApiBase());
    setApexKey(getStoredApexApiKey() ?? "");
    setOpenai(getStoredLlmKey("openai") ?? "");
    setAnthropic(getStoredLlmKey("anthropic") ?? "");
    setPerplexity(getStoredLlmKey("perplexity") ?? "");
    setXai(getStoredLlmKey("xai") ?? "");
  }, []);

  useEffect(() => {
    refreshLocal();
  }, [refreshLocal]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    (async () => {
      const p = await fetchPublicSettings(getApiBase());
      if (!cancelled) setPub(p);
    })();
    return () => {
      cancelled = true;
    };
  }, [open]);

  function saveAllToBrowser() {
    setMsg(null);
    setStoredApiBase(apiBase.trim() || null);
    setStoredApexApiKey(apexKey.trim() || null);
    setStoredLlmKey("openai", openai.trim() || null);
    setStoredLlmKey("anthropic", anthropic.trim() || null);
    setStoredLlmKey("perplexity", perplexity.trim() || null);
    setStoredLlmKey("xai", xai.trim() || null);
    refreshLocal();
    setMsg(
      "Saved in this browser. APEX URL/key and provider keys are stored locally; LLM keys are sent with each API call (X-Client-*-Key). No .env required for the UI.",
    );
  }

  function clearLlmFromBrowser() {
    setStoredLlmKey("openai", null);
    setStoredLlmKey("anthropic", null);
    setStoredLlmKey("perplexity", null);
    setStoredLlmKey("xai", null);
    setOpenai("");
    setAnthropic("");
    setPerplexity("");
    setXai("");
    setMsg("Cleared provider keys from this browser.");
  }

  async function pushLlmToServerMemory() {
    setBusy(true);
    setMsg(null);
    try {
      const payload: Record<string, string> = {};
      if (openai.trim()) payload.openai_api_key = openai.trim();
      if (anthropic.trim()) payload.anthropic_api_key = anthropic.trim();
      if (perplexity.trim()) payload.perplexity_api_key = perplexity.trim();
      if (xai.trim()) payload.xai_api_key = xai.trim();
      if (Object.keys(payload).length === 0) {
        setMsg("Enter at least one key before pushing to server memory.");
        setBusy(false);
        return;
      }
      await apiPost("/api/settings/runtime-llm-keys", payload);
      setMsg("Also copied keys into API server memory (until restart). Prefer browser-only storage above for local use.");
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function clearServerLlmMemory() {
    setBusy(true);
    setMsg(null);
    try {
      const r = await fetch(`${getApiBase()}/api/settings/runtime-llm-keys`, {
        method: "DELETE",
        headers: apiHeaders(false),
      });
      if (!r.ok) throw new Error(await r.text());
      setMsg("Server-side LLM overrides cleared.");
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  }

  const clientHeadersOk = pub?.allow_client_llm_headers !== false;

  return (
    <div className="mt-4 border-t border-[var(--border-default)] pt-4">
      <button
        type="button"
        className="text-xs text-[var(--accent)] hover:underline"
        onClick={() => setOpen((o) => !o)}
      >
        {open ? "Hide" : "Show"} connection & API keys
      </button>
      {open ? (
        <div className="mt-3 space-y-4 rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-4 text-xs text-[var(--text-secondary)]">
          <p className="text-[var(--text-muted)]">
            Everything below is optional and lives in <strong className="text-[var(--text-secondary)]">this browser</strong> unless you use
            &quot;server memory&quot;. You do not need <code className="font-mono">.env</code> on the frontend. Provider keys are attached to
            each request automatically.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-[var(--text-muted)]">API base URL</span>
              <input
                className="input w-full px-2 py-1.5 font-mono text-xs"
                value={apiBase}
                onChange={(e) => setApiBase(e.target.value)}
                placeholder="http://localhost:8000"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[var(--text-muted)]">APEX API key (X-API-Key)</span>
              <input
                className="input w-full px-2 py-1.5 font-mono text-xs"
                type="password"
                autoComplete="off"
                value={apexKey}
                onChange={(e) => setApexKey(e.target.value)}
                placeholder="if the API enforces APEX_API_KEY"
              />
            </label>
          </div>

          <div className="space-y-2 border-t border-[var(--border-default)] pt-3">
            <p className="font-medium text-[var(--text-primary)]">LLM provider keys (browser → each API request)</p>
            {!clientHeadersOk && pub ? (
              <p className="text-[var(--warning)]">
                Server has disabled client LLM headers. Set <code className="font-mono">APEX_ALLOW_CLIENT_LLM_HEADERS=true</code> (default is
                on).
              </p>
            ) : (
              <p className="text-[var(--text-muted)]">
                Used for synthesis, intelligence, etc. Stored in localStorage and sent as <code className="font-mono">X-Client-OpenAI-Key</code>{" "}
                / Anthropic / Perplexity / xAI headers—no environment file needed for local use.
              </p>
            )}
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="text-[var(--text-muted)]">OpenAI</span>
                <input
                  className="input w-full px-2 py-1.5 font-mono text-xs"
                  type="password"
                  autoComplete="off"
                  value={openai}
                  onChange={(e) => setOpenai(e.target.value)}
                  placeholder="sk-…"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[var(--text-muted)]">Anthropic</span>
                <input
                  className="input w-full px-2 py-1.5 font-mono text-xs"
                  type="password"
                  autoComplete="off"
                  value={anthropic}
                  onChange={(e) => setAnthropic(e.target.value)}
                  placeholder="sk-ant-…"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[var(--text-muted)]">Perplexity</span>
                <input
                  className="input w-full px-2 py-1.5 font-mono text-xs"
                  type="password"
                  autoComplete="off"
                  value={perplexity}
                  onChange={(e) => setPerplexity(e.target.value)}
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[var(--text-muted)]">xAI</span>
                <input
                  className="input w-full px-2 py-1.5 font-mono text-xs"
                  type="password"
                  autoComplete="off"
                  value={xai}
                  onChange={(e) => setXai(e.target.value)}
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-primary py-1 text-xs" onClick={saveAllToBrowser}>
                Save all to browser
              </button>
              <button type="button" className="btn-secondary py-1 text-xs" onClick={clearLlmFromBrowser}>
                Clear provider keys
              </button>
            </div>
          </div>

          {pub?.allow_runtime_llm_keys ? (
            <div className="space-y-2 border-t border-[var(--border-default)] pt-3">
              <p className="font-medium text-[var(--text-primary)]">Optional: duplicate keys into server RAM</p>
              <p className="text-[var(--text-muted)]">
                For Celery/background jobs that do not receive browser headers. Not required for the Content UI.
              </p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-secondary py-1 text-xs" disabled={busy} onClick={pushLlmToServerMemory}>
                  Push current keys to server
                </button>
                <button type="button" className="btn-secondary py-1 text-xs" disabled={busy} onClick={clearServerLlmMemory}>
                  Clear server LLM memory
                </button>
              </div>
            </div>
          ) : null}

          {pub?.apex_gate_enabled ? (
            <p className="text-[var(--warning)]">
              This API requires <code className="font-mono">X-API-Key</code>. Paste the same value as server <code className="font-mono">APEX_API_KEY</code>{" "}
              in the field above (or clear <code className="font-mono">APEX_API_KEY</code> on the server for open local dev).
            </p>
          ) : null}

          {!pub && open ? (
            <p className="text-[var(--text-muted)]">Could not reach /api/settings/public — check API base URL and that the backend is running.</p>
          ) : null}

          {msg ? <p className="text-sm text-[var(--text-primary)]">{msg}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
