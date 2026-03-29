"use client";

import { useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { Modal } from "@/components/Modal";
import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api";
import type { RefreshFn, SetMsg, StylePreset } from "./types";

const PLATFORMS = ["universal", "linkedin", "telegram", "twitter", "email", "blog", "youtube"];

interface Props {
  presets: StylePreset[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function TemplatesTab({ presets, setMsg, refresh }: Props) {
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<StylePreset | null>(null);
  const [form, setForm] = useState({ name: "", instructions: "", target_platform: "universal", word_count_hint: "", category: "" });
  const [aiDesc, setAiDesc] = useState("");
  const [aiPlatform, setAiPlatform] = useState("universal");
  const [aiLang, setAiLang] = useState("en");
  const [busyAi, setBusyAi] = useState(false);

  function resetForm() {
    setForm({ name: "", instructions: "", target_platform: "universal", word_count_hint: "", category: "" });
  }

  function openEdit(p: StylePreset) {
    setEditing(p);
    setForm({
      name: p.name,
      instructions: p.instructions,
      target_platform: p.target_platform || "universal",
      word_count_hint: p.word_count_hint ? String(p.word_count_hint) : "",
      category: p.category || "",
    });
  }

  async function save() {
    if (!form.name.trim() || !form.instructions.trim()) {
      setMsg("Name and instructions are required.");
      return;
    }
    setMsg(null);
    const payload = {
      name: form.name.trim(),
      instructions: form.instructions.trim(),
      target_platform: form.target_platform || null,
      word_count_hint: form.word_count_hint ? parseInt(form.word_count_hint, 10) || null : null,
      category: form.category.trim() || null,
    };
    try {
      if (editing) {
        await apiPatch(`/api/content/style-presets/${editing.id}`, payload);
        setMsg("Template updated.");
      } else {
        await apiPost("/api/content/style-presets", payload);
        setMsg("Template created.");
      }
      setEditing(null);
      setCreating(false);
      resetForm();
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function remove(id: string) {
    if (!confirm("Delete this template?")) return;
    setMsg(null);
    try {
      await apiDelete(`/api/content/style-presets/${id}`);
      setMsg("Template removed.");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function aiGenerate() {
    if (!aiDesc.trim()) {
      setMsg("Describe what kind of content you want.");
      return;
    }
    setBusyAi(true);
    setMsg(null);
    try {
      const r = await apiPost<{ instructions: string }>("/api/content/style-presets/ai-generate", {
        description: aiDesc.trim(),
        target_platform: aiPlatform,
        language: aiLang,
      });
      setForm((f) => ({ ...f, instructions: r.instructions, target_platform: aiPlatform }));
      setAiDesc("");
      setMsg("AI generated the instructions — review and save.");
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusyAi(false);
    }
  }

  const cols: Column<StylePreset>[] = [
    { key: "name", header: "Name", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "platform", header: "Platform", render: (r) => r.target_platform || "—", className: "text-xs" },
    { key: "words", header: "Words", render: (r) => (r.word_count_hint ? `~${r.word_count_hint}` : "—"), className: "text-xs" },
    { key: "category", header: "Category", render: (r) => r.category || "—", className: "text-xs" },
    {
      key: "instructions",
      header: "Instructions",
      render: (r) => (
        <span className="line-clamp-2 max-w-sm text-xs text-[var(--text-secondary)]">{r.instructions}</span>
      ),
    },
    {
      key: "actions",
      header: "",
      render: (r) => (
        <div className="flex gap-1">
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => openEdit(r)}>
            Edit
          </button>
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => remove(r.id)}>
            Delete
          </button>
        </div>
      ),
    },
  ];

  const formOpen = creating || !!editing;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <p className="text-xs text-[var(--text-muted)]">
          Reusable writing-style templates. Select one when generating posts. AI can auto-create instructions from a description.
        </p>
        <button
          type="button"
          className="btn-primary text-sm"
          onClick={() => {
            resetForm();
            setCreating(true);
          }}
        >
          + New template
        </button>
      </div>

      <DataTable
        columns={cols}
        rows={presets}
        rowKey={(r) => r.id}
        emptyTitle="No templates"
        emptyHint='Click "+ New template" to create one.'
      />

      <div className="rounded-lg border border-[var(--border-default)] p-4 space-y-3">
        <p className="text-xs font-medium text-[var(--accent)]">AI-generate instructions</p>
        <p className="text-xs text-[var(--text-muted)]">
          Describe the style you want (e.g. "short LinkedIn posts for fintech audience, professional but not boring,
          numbers and data, 300 words max") and AI will generate a full template prompt.
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <textarea
            className="input min-h-[64px] flex-1 px-3 py-2 text-sm"
            value={aiDesc}
            onChange={(e) => setAiDesc(e.target.value)}
            placeholder="Describe the writing style…"
          />
          <label className="text-xs text-[var(--text-secondary)]">
            Platform
            <select className="input mt-1 block px-3 py-2 text-sm" value={aiPlatform} onChange={(e) => setAiPlatform(e.target.value)}>
              {PLATFORMS.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[var(--text-secondary)]">
            Lang
            <select className="input mt-1 block px-3 py-2 text-sm" value={aiLang} onChange={(e) => setAiLang(e.target.value)}>
              <option value="en">EN</option>
              <option value="ru">RU</option>
            </select>
          </label>
          <button type="button" className="btn-primary" disabled={busyAi} onClick={aiGenerate}>
            {busyAi ? "Generating…" : "AI Generate"}
          </button>
        </div>
      </div>

      <Modal
        open={formOpen}
        onClose={() => {
          setCreating(false);
          setEditing(null);
        }}
        title={editing ? `Edit: ${editing.name}` : "New template"}
        wide
      >
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-xs text-[var(--text-secondary)]">
              Name
              <input
                className="input mt-1 w-full px-3 py-2 text-sm"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              />
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Target platform
              <select
                className="input mt-1 w-full px-3 py-2 text-sm"
                value={form.target_platform}
                onChange={(e) => setForm((f) => ({ ...f, target_platform: e.target.value }))}
              >
                {PLATFORMS.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-xs text-[var(--text-secondary)]">
              Word count hint
              <input
                className="input mt-1 w-full px-3 py-2 text-sm"
                type="number"
                value={form.word_count_hint}
                onChange={(e) => setForm((f) => ({ ...f, word_count_hint: e.target.value }))}
                placeholder="e.g. 1300"
              />
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Category
              <input
                className="input mt-1 w-full px-3 py-2 text-sm"
                value={form.category}
                onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
                placeholder="e.g. macro analysis"
              />
            </label>
          </div>
          <label className="block text-xs text-[var(--text-secondary)]">
            Instructions (the AI writing-style prompt)
            <textarea
              className="input mt-1 min-h-[180px] w-full px-3 py-2 text-sm"
              value={form.instructions}
              onChange={(e) => setForm((f) => ({ ...f, instructions: e.target.value }))}
              placeholder="Tone, structure, word count, CTA style, do's and don'ts…"
            />
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setCreating(false);
                setEditing(null);
              }}
            >
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={save}>
              Save
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
