"use client";

import { useState } from "react";
import { DataTable, type Column } from "@/components/DataTable";
import { apiDelete, apiPatch, apiPost } from "@/lib/api";
import type { CalEntry, Draft, RefreshFn, SetMsg } from "./types";

interface Props {
  calendar: CalEntry[];
  drafts: Draft[];
  setMsg: SetMsg;
  refresh: RefreshFn;
}

export function CalendarTab({ calendar, drafts, setMsg, refresh }: Props) {
  const [draftId, setDraftId] = useState("");
  const [platform, setPlatform] = useState("linkedin");
  const [when, setWhen] = useState("");

  async function addEntry() {
    if (!draftId || !when) {
      setMsg("Select draft and date/time.");
      return;
    }
    setMsg(null);
    try {
      const iso = new Date(when).toISOString();
      await apiPost("/api/content/calendar", {
        draft_id: draftId,
        platform,
        scheduled_at: iso,
        status: "scheduled",
      });
      setMsg("Scheduled.");
      setWhen("");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function changeStatus(id: string, status: string) {
    setMsg(null);
    try {
      await apiPatch(`/api/content/calendar/${id}`, { status });
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  async function remove(id: string) {
    if (!confirm("Delete this calendar entry?")) return;
    setMsg(null);
    try {
      await apiDelete(`/api/content/calendar/${id}`);
      setMsg("Entry removed.");
      await refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }

  const draftMap = new Map(drafts.map((d) => [d.id, d]));

  const cols: Column<CalEntry>[] = [
    { key: "when", header: "When", render: (r) => r.scheduled_at?.slice(0, 16) || "—", className: "text-xs" },
    { key: "platform", header: "Platform", render: (r) => r.platform },
    {
      key: "draft",
      header: "Draft",
      render: (r) => {
        const d = draftMap.get(r.draft_id);
        return d ? <span className="text-sm">{d.topic}</span> : <span className="font-mono text-xs">{r.draft_id.slice(0, 8)}…</span>;
      },
    },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <select
          className="input py-1 font-mono text-xs"
          value={r.status}
          onChange={(e) => void changeStatus(r.id, e.target.value)}
        >
          <option value="scheduled">scheduled</option>
          <option value="published">published</option>
          <option value="cancelled">cancelled</option>
        </select>
      ),
    },
    { key: "notes", header: "Notes", render: (r) => r.notes || "—", className: "text-xs text-[var(--text-muted)]" },
    {
      key: "actions",
      header: "",
      render: (r) => (
        <button type="button" className="btn-secondary py-1 text-xs" onClick={() => remove(r.id)}>
          Delete
        </button>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-[var(--text-secondary)]">
          Draft
          <select className="input mt-1 block min-w-[200px] px-3 py-2 text-sm" value={draftId} onChange={(e) => setDraftId(e.target.value)}>
            <option value="">Select…</option>
            {drafts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.topic}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-[var(--text-secondary)]">
          Platform
          <select className="input mt-1 block px-3 py-2 text-sm" value={platform} onChange={(e) => setPlatform(e.target.value)}>
            <option value="linkedin">LinkedIn</option>
            <option value="telegram">Telegram</option>
            <option value="twitter">Twitter/X</option>
            <option value="email">Email</option>
          </select>
        </label>
        <label className="text-xs text-[var(--text-secondary)]">
          Date / time
          <input
            className="input mt-1 block px-3 py-2 font-mono text-sm"
            type="datetime-local"
            value={when}
            onChange={(e) => setWhen(e.target.value)}
          />
        </label>
        <button type="button" className="btn-primary" onClick={addEntry}>
          Schedule
        </button>
      </div>

      <DataTable
        columns={cols}
        rows={calendar}
        rowKey={(r) => r.id}
        emptyTitle="No scheduled entries"
        emptyHint="Schedule a draft above."
      />
    </div>
  );
}
