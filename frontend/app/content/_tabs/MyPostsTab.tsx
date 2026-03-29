"use client";

import { useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { getApiBase } from "@/lib/api-base";
import { apiDelete, apiGet, apiHeaders, apiPatch } from "@/lib/api";
import type { Draft, DraftDetail, RefreshFn, SetMsg } from "./types";

interface Props {
  drafts: Draft[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function MyPostsTab({ drafts, setMsg, refresh }: Props) {
  const [editing, setEditing] = useState<DraftDetail | null>(null);
  const [form, setForm] = useState({ topic: "", body: "", status: "draft", language: "en", tags: "" });

  async function openEdit(id: string) {
    setMsg(null);
    try {
      const d = await apiGet<DraftDetail>(`/api/content/drafts/${id}`);
      setEditing(d);
      setForm({
        topic: d.topic,
        body: d.body || "",
        status: d.status,
        language: d.language || "en",
        tags: (d.tags || []).join(", "),
      });
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function saveEdit() {
    if (!editing) return;
    setMsg(null);
    try {
      await apiPatch(`/api/content/drafts/${editing.id}`, {
        topic: form.topic.trim() || undefined,
        body: form.body || undefined,
        status: form.status || undefined,
        language: form.language || undefined,
        tags: form.tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setMsg("Draft updated.");
      setEditing(null);
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function deleteDraft(id: string) {
    if (!confirm("Delete this draft and its calendar entries?")) return;
    setMsg(null);
    try {
      await apiDelete(`/api/content/drafts/${id}`);
      setMsg("Draft deleted.");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function download(path: string, filename: string) {
    const r = await fetch(`${getApiBase()}${path}`, { headers: apiHeaders(false) });
    if (!r.ok) {
      setMsg(await r.text());
      return;
    }
    const blob = await r.blob();
    const u = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = u;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(u);
  }

  async function changeStatus(id: string, status: string) {
    try {
      await apiPatch(`/api/content/drafts/${id}`, { status });
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  const cols: Column<Draft>[] = [
    { key: "topic", header: "Topic", render: (r) => <span className="font-medium">{r.topic}</span> },
    { key: "format", header: "Format", render: (r) => r.format || "—", className: "text-xs" },
    { key: "lang", header: "Lang", render: (r) => r.language || "—", className: "text-xs" },
    {
      key: "tags",
      header: "Tags",
      render: (r) => (
        <span className="text-xs text-[var(--text-muted)]">{(r.tags || []).join(", ") || "—"}</span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <select
          className="input py-1 font-mono text-xs"
          value={r.status}
          onChange={(e) => {
            e.stopPropagation();
            void changeStatus(r.id, e.target.value);
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <option value="draft">draft</option>
          <option value="scheduled">scheduled</option>
          <option value="published">published</option>
        </select>
      ),
    },
    { key: "created", header: "Created", render: (r) => r.created_at?.slice(0, 10) || "—", className: "text-xs" },
    {
      key: "actions",
      header: "",
      render: (r) => (
        <div className="flex gap-1">
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              void openEdit(r.id);
            }}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              void download(`/api/content/drafts/${r.id}/pdf`, `${r.topic.slice(0, 30)}.pdf`);
            }}
          >
            PDF
          </button>
          {r.format === "powerpoint" && (
            <button
              type="button"
              className="btn-secondary py-1 text-xs"
              onClick={(e) => {
                e.stopPropagation();
                void download(`/api/content/drafts/${r.id}/pptx`, `${r.topic.slice(0, 30)}.pptx`);
              }}
            >
              PPTX
            </button>
          )}
          <button
            type="button"
            className="btn-secondary py-1 text-xs"
            onClick={(e) => {
              e.stopPropagation();
              void deleteDraft(r.id);
            }}
          >
            Delete
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <p className="text-xs text-[var(--text-muted)]">
        All generated drafts. Click Edit to modify body, tags, status. Export as PDF or PPTX.
      </p>

      <DataTable
        columns={cols}
        rows={drafts}
        rowKey={(r) => r.id}
        emptyTitle="No drafts"
        emptyHint='Go to "Create Post" tab to generate content.'
      />

      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Edit: ${editing?.topic || ""}`} wide>
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-3">
            <label className="text-xs text-[var(--text-secondary)]">
              Topic
              <input
                className="input mt-1 w-full px-3 py-2 text-sm"
                value={form.topic}
                onChange={(e) => setForm((f) => ({ ...f, topic: e.target.value }))}
              />
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Status
              <select className="input mt-1 w-full px-3 py-2 text-sm" value={form.status} onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}>
                <option value="draft">draft</option>
                <option value="scheduled">scheduled</option>
                <option value="published">published</option>
              </select>
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Language
              <select className="input mt-1 w-full px-3 py-2 text-sm" value={form.language} onChange={(e) => setForm((f) => ({ ...f, language: e.target.value }))}>
                <option value="en">English</option>
                <option value="ru">Russian</option>
                <option value="both">EN + RU</option>
              </select>
            </label>
          </div>
          <label className="block text-xs text-[var(--text-secondary)]">
            Tags (comma-separated)
            <input
              className="input mt-1 w-full px-3 py-2 text-sm"
              value={form.tags}
              onChange={(e) => setForm((f) => ({ ...f, tags: e.target.value }))}
              placeholder="fintech, macro, outreach"
            />
          </label>
          <label className="block text-xs text-[var(--text-secondary)]">
            Body
            <textarea
              className="input mt-1 min-h-[260px] w-full px-3 py-2 font-mono text-xs"
              value={form.body}
              onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))}
            />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="btn-secondary" onClick={() => setEditing(null)}>
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={saveEdit}>
              Save
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
