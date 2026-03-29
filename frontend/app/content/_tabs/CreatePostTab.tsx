"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { apiGet, apiPost } from "@/lib/api";
import type { FormatItem, RawPostRow, RefreshFn, SetMsg, Source, StylePreset } from "./types";

interface Props {
  sources: Source[];
  formats: FormatItem[];
  presets: StylePreset[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function CreatePostTab({ sources, formats, presets, setMsg, refresh }: Props) {
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([]);
  const [rawPosts, setRawPosts] = useState<RawPostRow[]>([]);
  const [selectedPostIds, setSelectedPostIds] = useState<Set<string>>(new Set());
  const [selectedFormats, setSelectedFormats] = useState<Set<string>>(new Set());
  const [topic, setTopic] = useState("");
  const [language, setLanguage] = useState("en");
  const [presetId, setPresetId] = useState("");
  const [styleExtra, setStyleExtra] = useState("");
  const [manualContext, setManualContext] = useState("");
  const [pasteBody, setPasteBody] = useState("");
  const [pasteLabel, setPasteLabel] = useState("pasted");
  const [importUrl, setImportUrl] = useState("");
  const [busySynth, setBusySynth] = useState(false);
  const [busyRaw, setBusyRaw] = useState(false);
  const [loadingPosts, setLoadingPosts] = useState(false);
  const skipRef = useRef(false);

  const loadPosts = useCallback(async () => {
    const qs = new URLSearchParams();
    qs.set("limit", "150");
    if (selectedSourceIds.length) qs.set("content_source_ids", selectedSourceIds.join(","));
    setLoadingPosts(true);
    try {
      const r = await apiGet<{ items: RawPostRow[] }>(`/api/content/raw-posts?${qs}`);
      setRawPosts(r.items || []);
    } catch (e) {
      setMsg(String(e));
    } finally {
      setLoadingPosts(false);
    }
  }, [selectedSourceIds, setMsg]);

  useEffect(() => {
    if (!skipRef.current) {
      skipRef.current = true;
      void loadPosts();
      return;
    }
    const t = setTimeout(() => void loadPosts(), 200);
    return () => clearTimeout(t);
  }, [loadPosts]);

  function toggleSource(id: string) {
    setSelectedSourceIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
    setSelectedPostIds(new Set());
  }

  function togglePost(id: string) {
    setSelectedPostIds((prev) => {
      const n = new Set(prev);
      if (n.has(id)) n.delete(id);
      else if (n.size < 12) n.add(id);
      return n;
    });
  }

  function toggleFormat(id: string) {
    setSelectedFormats((prev) => {
      const n = new Set(prev);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  async function addPasted() {
    if (!pasteBody.trim()) {
      setMsg("Paste text for a raw post.");
      return;
    }
    setBusyRaw(true);
    setMsg(null);
    try {
      await apiPost("/api/content/raw-posts/manual", {
        raw_text: pasteBody.trim(),
        source_label: pasteLabel.trim() || "pasted",
      });
      setPasteBody("");
      setMsg("Saved as manual raw post.");
      await loadPosts();
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusyRaw(false);
    }
  }

  async function addFromUrl() {
    if (!importUrl.trim()) {
      setMsg("Enter a URL.");
      return;
    }
    setBusyRaw(true);
    setMsg(null);
    try {
      const res = await apiPost<{ id: string; warning?: string | null }>("/api/content/raw-posts/from-url", {
        url: importUrl.trim(),
        label: "imported-url",
      });
      setImportUrl("");
      setMsg(
        res.warning
          ? `Imported as raw post. Note: ${res.warning}`
          : "URL imported as raw post (article text extracted when possible).",
      );
      await loadPosts();
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusyRaw(false);
    }
  }

  async function generate() {
    if (!topic.trim()) {
      setMsg("Enter a topic.");
      return;
    }
    const fmts = Array.from(selectedFormats);
    if (fmts.length === 0) {
      setMsg("Select at least one output format.");
      return;
    }
    const ids = Array.from(selectedPostIds);
    if (ids.length === 0 && !manualContext.trim()) {
      setMsg("Select raw posts or provide manual notes.");
      return;
    }
    setBusySynth(true);
    setMsg(null);
    try {
      const r = await apiPost<{ items: { id: string; format: string }[] }>("/api/content/drafts/synthesize-batch", {
        topic: topic.trim(),
        raw_post_ids: ids,
        formats: fmts,
        language,
        manual_context: manualContext.trim() || null,
        style_preset_id: presetId || null,
        style_instructions: styleExtra.trim() || null,
      });
      setMsg(`Created ${r.items?.length ?? 0} draft(s). See "My Posts" tab.`);
      setSelectedPostIds(new Set());
      await refresh();
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusySynth(false);
    }
  }

  const postCols: Column<RawPostRow>[] = [
    {
      key: "check",
      header: "",
      render: (r) => (
        <input type="checkbox" checked={selectedPostIds.has(r.id)} onChange={() => togglePost(r.id)} />
      ),
      className: "w-10",
    },
    { key: "source", header: "Source", render: (r) => <span className="font-mono text-xs">{r.source}/{r.source_id}</span> },
    {
      key: "preview",
      header: "Preview",
      render: (r) => <span className="line-clamp-2 max-w-xs text-sm text-[var(--text-secondary)]">{r.preview}</span>,
    },
    { key: "status", header: "Status", render: (r) => r.status, className: "font-mono text-xs" },
    { key: "date", header: "Date", render: (r) => r.post_date?.slice(0, 10) || "—", className: "text-xs" },
  ];

  const newCount = rawPosts.filter((p) => p.status === "new").length;

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-4 text-xs text-[var(--text-secondary)] space-y-2">
        <p>
          <strong className="text-[var(--text-primary)]">Template (style)</strong> — tone, structure, length hints. They are{" "}
          <em>merged</em> into the AI prompt together with any extra style notes.
        </p>
        <p>
          <strong className="text-[var(--text-primary)]">Output formats</strong> — what to produce (LinkedIn post, PDF, video script, etc.).
          They set the task shape; they do not replace the template. Both apply: format = type of artifact, template = how it should read.
        </p>
      </div>

      {/* Step 1: Sources */}
      <div className="space-y-2">
        <h4 className="text-xs font-medium text-[var(--accent)]">1. Select sources</h4>
        <div className="flex flex-wrap gap-2">
          {sources.map((s) => (
            <label key={s.id} className="flex cursor-pointer items-center gap-1.5 text-xs">
              <input type="checkbox" checked={selectedSourceIds.includes(s.id)} onChange={() => toggleSource(s.id)} />
              <span className="font-medium text-[var(--text-primary)]">{s.name}</span>
              <span className="text-[var(--text-muted)]">({s.type})</span>
            </label>
          ))}
          {sources.length === 0 && (
            <p className="text-xs text-[var(--text-muted)]">No sources yet. Add them in the Sources tab.</p>
          )}
        </div>
      </div>

      {/* Step 2: Raw posts */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-medium text-[var(--accent)]">2. Pick raw posts ({selectedPostIds.size} selected)</h4>
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            disabled={newCount === 0}
            onClick={() => {
              const ids = rawPosts.filter((p) => p.status === "new").slice(0, 8).map((p) => p.id);
              setSelectedPostIds(new Set(ids));
            }}
          >
            Select first 8 new
          </button>
        </div>
        {loadingPosts ? (
          <p className="text-xs text-[var(--text-muted)]">Loading…</p>
        ) : (
          <DataTable columns={postCols} rows={rawPosts} rowKey={(r) => r.id} emptyTitle="No posts" emptyHint="Select sources or add manually below." maxHeight="260px" />
        )}
      </div>

      {/* Paste / URL */}
      <div className="grid gap-4 rounded-lg border border-[var(--border-default)] p-4 md:grid-cols-2">
        <div className="space-y-2">
          <p className="text-xs font-medium text-[var(--accent)]">Paste text as raw post</p>
          <input className="input w-full px-3 py-2 text-sm" value={pasteLabel} onChange={(e) => setPasteLabel(e.target.value)} placeholder="Label" />
          <textarea className="input min-h-[64px] w-full px-3 py-2 text-sm" value={pasteBody} onChange={(e) => setPasteBody(e.target.value)} placeholder="Text…" />
          <button type="button" className="btn-secondary text-xs" disabled={busyRaw} onClick={addPasted}>
            {busyRaw ? "…" : "Save pasted text"}
          </button>
        </div>
        <div className="space-y-2">
          <p className="text-xs font-medium text-[var(--accent)]">Import page by URL</p>
          <p className="text-[11px] leading-relaxed text-[var(--text-muted)]">
            Fetches the page on the <strong>server</strong>, extracts main article text (Medium/Substack articles work best with a{" "}
            <strong>direct post URL</strong>, not a profile/home). X/Twitter is blocked here (needs API). Telegram{" "}
            <code className="text-[var(--text-secondary)]">t.me</code> links are not supported via HTTP — use RSSHub RSS or paste text.
          </p>
          <input className="input w-full px-3 py-2 font-mono text-sm" value={importUrl} onChange={(e) => setImportUrl(e.target.value)} placeholder="https://…" />
          <button type="button" className="btn-secondary text-xs" disabled={busyRaw} onClick={addFromUrl}>
            {busyRaw ? "…" : "Fetch URL → raw post"}
          </button>
        </div>
      </div>

      {/* Step 3: Settings */}
      <div className="space-y-3">
        <h4 className="text-xs font-medium text-[var(--accent)]">3. Configure</h4>
        <div className="grid gap-4 md:grid-cols-3">
          <label className="text-xs text-[var(--text-secondary)]">
            Topic
            <input className="input mt-1 w-full px-3 py-2 text-sm" value={topic} onChange={(e) => setTopic(e.target.value)} />
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Language
            <select className="input mt-1 w-full px-3 py-2 text-sm" value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="en">English</option>
              <option value="ru">Russian</option>
              <option value="both">EN + RU</option>
            </select>
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Style template (optional)
            <select className="input mt-1 w-full px-3 py-2 text-sm" value={presetId} onChange={(e) => setPresetId(e.target.value)}>
              <option value="">None</option>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} {p.target_platform ? `(${p.target_platform})` : ""}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="block text-xs text-[var(--text-secondary)]">
          Extra style notes
          <textarea className="input mt-1 min-h-[48px] w-full px-3 py-2 text-sm" value={styleExtra} onChange={(e) => setStyleExtra(e.target.value)} placeholder="Tone overrides, special instructions…" />
        </label>
        <label className="block text-xs text-[var(--text-secondary)]">
          Manual notes / context (optional if posts selected)
          <textarea className="input mt-1 min-h-[56px] w-full px-3 py-2 text-sm" value={manualContext} onChange={(e) => setManualContext(e.target.value)} placeholder="Angle, bullets, transcript…" />
        </label>
      </div>

      {/* Step 4: Formats */}
      <div className="space-y-2">
        <h4 className="text-xs font-medium text-[var(--accent)]">4. Output formats</h4>
        <div className="flex flex-wrap gap-3">
          {formats.map((f) => (
            <label key={f.id} className="flex cursor-pointer items-center gap-2 text-sm">
              <input type="checkbox" checked={selectedFormats.has(f.id)} onChange={() => toggleFormat(f.id)} />
              <span>{f.label}</span>
            </label>
          ))}
        </div>
      </div>

      {/* Generate */}
      <button type="button" className="btn-primary" disabled={busySynth} onClick={generate}>
        {busySynth ? "Generating…" : "Generate selected formats"}
      </button>
    </div>
  );
}
