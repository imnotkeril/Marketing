"use client";

import { useCallback, useEffect, useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { apiDelete, apiGet, apiPatch, apiPost, apiPostEmpty } from "@/lib/api";
import type { RawPostRow, RefreshFn, SetMsg, Source } from "./types";

const SOURCE_TYPES = [
  { id: "rss", label: "RSS / Atom" },
  { id: "web", label: "Web URL" },
  { id: "telegram", label: "Telegram (MTProto)" },
  { id: "twitter", label: "Twitter / X" },
];

interface Props {
  sources: Source[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function SourcesTab({ sources, setMsg, refresh }: Props) {
  const [sourceType, setSourceType] = useState("rss");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [busySource, setBusySource] = useState<string | null>(null);
  const [settingsSource, setSettingsSource] = useState<Source | null>(null);
  const [configDraft, setConfigDraft] = useState<Record<string, string>>({});
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [rawPosts, setRawPosts] = useState<RawPostRow[]>([]);
  const [loadingPosts, setLoadingPosts] = useState(false);

  const loadPostsForSource = useCallback(
    async (sourceId: string) => {
      setLoadingPosts(true);
      try {
        const r = await apiGet<{ items: RawPostRow[] }>(
          `/api/content/raw-posts?content_source_ids=${sourceId}&limit=100`
        );
        setRawPosts(r.items || []);
      } catch (e) {
        setMsg(String(e));
      } finally {
        setLoadingPosts(false);
      }
    },
    [setMsg]
  );

  useEffect(() => {
    if (selectedSourceId) void loadPostsForSource(selectedSourceId);
  }, [selectedSourceId, loadPostsForSource]);

  async function addSource() {
    if (!name.trim()) {
      setMsg("Enter source name.");
      return;
    }
    setMsg(null);
    try {
      const cfg: Record<string, string> = {};
      if (url.trim()) cfg.url = url.trim();
      const r = await apiPost<{ id: string; duplicate?: boolean }>("/api/content/sources", {
        name: name.trim(),
        source_type: sourceType,
        config: cfg,
      });
      setMsg(r.duplicate ? "Duplicate URL — kept existing source." : "Source added.");
      setName("");
      setUrl("");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function ingest(id: string) {
    setBusySource(id);
    setMsg(null);
    try {
      const r = await apiPostEmpty<{
        ingested?: number;
        entries_in_feed?: number;
        hint?: string | null;
      }>(`/api/content/sources/${id}/ingest`);
      const n = r.ingested ?? 0;
      setMsg(`Ingested ${n} post(s).${r.hint && n === 0 ? " " + r.hint : ""}`);
      await refresh();
      if (selectedSourceId === id) await loadPostsForSource(id);
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusySource(null);
    }
  }

  async function deleteSource(id: string, purge: boolean) {
    if (!confirm(purge ? "Delete source AND all its raw posts?" : "Delete source only?")) return;
    setMsg(null);
    try {
      await apiDelete(`/api/content/sources/${id}?purge_raw_posts=${purge}`);
      setMsg("Source removed.");
      if (selectedSourceId === id) {
        setSelectedSourceId(null);
        setRawPosts([]);
      }
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  function openSettings(s: Source) {
    setSettingsSource(s);
    setConfigDraft({ ...(s.config || {}) });
  }

  async function saveSettings() {
    if (!settingsSource) return;
    setMsg(null);
    try {
      await apiPatch(`/api/content/sources/${settingsSource.id}`, { config: configDraft });
      setMsg("Source config saved.");
      setSettingsSource(null);
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  const sourceCols: Column<Source>[] = [
    { key: "name", header: "Name", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "type", header: "Type", render: (r) => r.type },
    {
      key: "url",
      header: "URL",
      render: (r) => (
        <span className="max-w-[200px] truncate font-mono text-xs text-[var(--text-muted)]">
          {r.config?.url || "—"}
        </span>
      ),
    },
    { key: "fetched", header: "Fetched", render: (r) => r.last_fetched_at?.slice(0, 16) || "—", className: "text-xs" },
    { key: "posts", header: "Posts", render: (r) => r.total_posts_fetched ?? 0, className: "font-mono text-xs" },
    {
      key: "actions",
      header: "",
      render: (r) => (
        <div className="flex gap-1">
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            disabled={busySource === r.id}
            onClick={(e) => {
              e.stopPropagation();
              void ingest(r.id);
            }}
          >
            {busySource === r.id ? "…" : "Ingest"}
          </button>
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              openSettings(r);
            }}
          >
            Settings
          </button>
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              void deleteSource(r.id, false);
            }}
          >
            Delete
          </button>
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              void deleteSource(r.id, true);
            }}
          >
            Del+purge
          </button>
        </div>
      ),
    },
  ];

  const postCols: Column<RawPostRow>[] = [
    { key: "source", header: "Source", render: (r) => <span className="font-mono text-xs">{r.source} / {r.source_id}</span> },
    {
      key: "preview",
      header: "Preview",
      render: (r) => <span className="line-clamp-2 max-w-xs text-sm text-[var(--text-secondary)]">{r.preview}</span>,
    },
    { key: "status", header: "Status", render: (r) => r.status, className: "font-mono text-xs" },
    { key: "date", header: "Date", render: (r) => r.post_date?.slice(0, 10) || "—", className: "text-xs" },
  ];

  const configFields =
    settingsSource?.type === "telegram"
      ? [
          { key: "api_id", label: "API ID" },
          { key: "api_hash", label: "API Hash" },
          { key: "channel", label: "Channel username or ID" },
          { key: "session_string", label: "Session string" },
        ]
      : settingsSource?.type === "twitter"
        ? [{ key: "bearer_token", label: "Bearer Token" }]
        : [{ key: "url", label: "URL" }];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-[var(--text-secondary)]">
          Type
          <select
            className="input mt-1 block px-3 py-2 text-sm"
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value)}
          >
            {SOURCE_TYPES.map((t) => (
              <option key={t.id} value={t.id}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <input
          className="input px-3 py-2 text-sm"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Name"
        />
        <input
          className="input min-w-[220px] flex-1 px-3 py-2 font-mono text-sm"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://…"
        />
        <button type="button" className="btn-primary" onClick={addSource}>
          Add source
        </button>
      </div>

      {sourceType === "telegram" && (
        <p className="text-xs text-[var(--text-muted)]">
          <strong className="text-[var(--text-secondary)]">How it works in Telegram:</strong> reading a{" "}
          <em>public</em> channel does not require you to be the owner — a normal user session (API ID + Hash + session
          string) can subscribe and fetch messages. That is different from “bot API only”. This app does not run Telethon yet,
          so Ingest will show “not implemented”. Use{" "}
          <strong>RSSHub</strong> (or similar) to expose the channel as RSS and add it as an <strong>RSS</strong> source
          here. Save API credentials in Settings for when MTProto is wired up.
        </p>
      )}

      <DataTable
        columns={sourceCols}
        rows={sources}
        rowKey={(r) => r.id}
        onRowClick={(r) => setSelectedSourceId(r.id === selectedSourceId ? null : r.id)}
        emptyTitle="No sources"
        emptyHint="Add an RSS, Web, or Telegram source above."
      />

      {selectedSourceId && (
        <div className="space-y-2 rounded-lg border border-[var(--border-default)] p-4">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-medium text-[var(--accent)]">
              Raw posts from: {sources.find((s) => s.id === selectedSourceId)?.name || selectedSourceId}
            </h4>
            <button
              type="button"
              className="text-xs text-[var(--text-muted)] hover:underline"
              onClick={() => {
                setSelectedSourceId(null);
                setRawPosts([]);
              }}
            >
              Close
            </button>
          </div>
          {loadingPosts ? (
            <p className="text-xs text-[var(--text-muted)]">Loading…</p>
          ) : (
            <DataTable
              columns={postCols}
              rows={rawPosts}
              rowKey={(r) => r.id}
              emptyTitle="No posts"
              emptyHint="Run Ingest on this source first."
              maxHeight="280px"
            />
          )}
        </div>
      )}

      <Modal open={!!settingsSource} onClose={() => setSettingsSource(null)} title={`Settings: ${settingsSource?.name || ""}`}>
        <div className="space-y-4">
          <p className="text-xs text-[var(--text-muted)]">
            Type: <strong>{settingsSource?.type}</strong>. Stored in source config (JSONB).
          </p>
          {settingsSource?.type === "telegram" && (
            <p className="text-[11px] leading-relaxed text-[var(--text-muted)]">
              Get <strong>api_id</strong> and <strong>api_hash</strong> at{" "}
              <a href="https://my.telegram.org" className="text-[var(--accent)] underline" target="_blank" rel="noreferrer">
                my.telegram.org
              </a>
              . Session string is produced after you log in with Telethon (not implemented in this build). Channel:{" "}
              <code>@username</code> or numeric ID.
            </p>
          )}
          {configFields.map((f) => (
            <label key={f.key} className="block text-xs text-[var(--text-secondary)]">
              {f.label}
              <input
                className="input mt-1 w-full px-3 py-2 font-mono text-sm"
                value={configDraft[f.key] || ""}
                onChange={(e) => setConfigDraft((prev) => ({ ...prev, [f.key]: e.target.value }))}
                placeholder={f.label}
              />
            </label>
          ))}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="btn-secondary" onClick={() => setSettingsSource(null)}>
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={saveSettings}>
              Save
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
