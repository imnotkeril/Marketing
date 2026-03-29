"use client";

import { useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { apiGet, apiPost } from "@/lib/api";
import type { Draft, DraftDetail, RefreshFn, SetMsg } from "./types";

interface Props {
  drafts: Draft[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function VideoTab({ drafts, setMsg, refresh }: Props) {
  const [detail, setDetail] = useState<DraftDetail | null>(null);
  const [genDraftId, setGenDraftId] = useState("");
  const [videoFmt, setVideoFmt] = useState("shorts");
  const [videoStyle, setVideoStyle] = useState("screencast");
  const [language, setLanguage] = useState("en");
  const [busy, setBusy] = useState(false);

  async function openDetail(id: string) {
    setMsg(null);
    try {
      const d = await apiGet<DraftDetail>(`/api/content/drafts/${id}`);
      setDetail(d);
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function generateVideo() {
    if (!genDraftId) {
      setMsg("Select a draft to generate video for.");
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      await apiPost(`/api/content/drafts/${genDraftId}/video`, {
        video_format: videoFmt,
        video_style: videoStyle,
        language,
        generate_idea: true,
        generate_script: true,
        regenerate_hook_only: false,
      });
      setMsg("Video idea + script generated.");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  }

  const videoDrafts = drafts.filter((d) => d.has_video);

  const cols: Column<Draft>[] = [
    { key: "topic", header: "Topic", render: (r) => <span className="font-medium">{r.topic}</span> },
    { key: "format", header: "Format", render: (r) => r.format || "—", className: "text-xs" },
    { key: "status", header: "Status", render: (r) => r.status, className: "font-mono text-xs" },
    { key: "created", header: "Created", render: (r) => r.created_at?.slice(0, 10) || "—", className: "text-xs" },
    {
      key: "actions",
      header: "",
      render: (r) => (
        <button type="button" className="btn-secondary py-1 text-xs" onClick={() => openDetail(r.id)}>
          View video
        </button>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="rounded-lg border border-[var(--border-default)] p-4 space-y-3">
        <p className="text-xs font-medium text-[var(--accent)]">Generate video idea + script for a draft</p>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs text-[var(--text-secondary)]">
            Draft
            <select className="input mt-1 block min-w-[200px] px-3 py-2 text-sm" value={genDraftId} onChange={(e) => setGenDraftId(e.target.value)}>
              <option value="">Select…</option>
              {drafts.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.topic} ({d.format})
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Format
            <select className="input mt-1 block px-3 py-2 text-sm" value={videoFmt} onChange={(e) => setVideoFmt(e.target.value)}>
              <option value="shorts">Shorts / Reels (~60s)</option>
              <option value="short">Short (~10m)</option>
              <option value="medium">Medium (~15m)</option>
              <option value="long">Long (~30m)</option>
            </select>
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Style
            <select className="input mt-1 block px-3 py-2 text-sm" value={videoStyle} onChange={(e) => setVideoStyle(e.target.value)}>
              <option value="screencast">Screencast</option>
              <option value="text_animation">Text animation</option>
              <option value="talking_head">Talking head</option>
            </select>
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Lang
            <select className="input mt-1 block px-3 py-2 text-sm" value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="en">EN</option>
              <option value="ru">RU</option>
            </select>
          </label>
          <button type="button" className="btn-primary" disabled={busy} onClick={generateVideo}>
            {busy ? "Generating…" : "Generate video"}
          </button>
        </div>
      </div>

      <h4 className="text-xs font-medium text-[var(--accent)]">Drafts with video content</h4>
      <DataTable
        columns={cols}
        rows={videoDrafts}
        rowKey={(r) => r.id}
        emptyTitle="No video drafts"
        emptyHint="Generate video for a draft above."
      />

      <Modal open={!!detail} onClose={() => setDetail(null)} title={`Video: ${detail?.topic || ""}`} wide>
        {detail && (
          <div className="space-y-4">
            <p className="text-xs text-[var(--text-muted)]">
              Format: {detail.video_format} | Style: {detail.video_style} | Duration: {detail.video_duration_seconds}s
            </p>
            {detail.video_idea != null ? (
              <div>
                <p className="mb-1 text-xs font-medium text-[var(--accent)]">Video idea</p>
                <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded bg-[var(--bg-elevated)] p-3 text-xs">
                  {String(typeof detail.video_idea === "string" ? detail.video_idea : JSON.stringify(detail.video_idea, null, 2))}
                </pre>
              </div>
            ) : null}
            {detail.video_script && (
              <div>
                <p className="mb-1 text-xs font-medium text-[var(--accent)]">Video script</p>
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded bg-[var(--bg-elevated)] p-3 text-xs">
                  {detail.video_script}
                </pre>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
