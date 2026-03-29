"use client";

import { useCallback, useEffect, useState } from "react";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { PageShell } from "@/components/PageShell";
import { Tabs } from "@/components/Tabs";
import { apiGet } from "@/lib/api";

import { CalendarTab } from "./_tabs/CalendarTab";
import { CreatePostTab } from "./_tabs/CreatePostTab";
import { MyPostsTab } from "./_tabs/MyPostsTab";
import { SourcesTab } from "./_tabs/SourcesTab";
import { TemplatesTab } from "./_tabs/TemplatesTab";
import { VideoTab } from "./_tabs/VideoTab";
import type { CalEntry, Draft, FormatItem, Source, StylePreset } from "./_tabs/types";

const TABS = [
  { id: "sources", label: "Sources" },
  { id: "templates", label: "Templates" },
  { id: "create", label: "Create Post" },
  { id: "posts", label: "My Posts" },
  { id: "video", label: "Video" },
  { id: "calendar", label: "Calendar" },
];

export default function ContentPage() {
  const [tab, setTab] = useState("sources");
  const [sources, setSources] = useState<Source[]>([]);
  const [formats, setFormats] = useState<FormatItem[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [calendar, setCalendar] = useState<CalEntry[]>([]);
  const [presets, setPresets] = useState<StylePreset[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setMsg(null);
    try {
      const [s, f, d, c, sp] = await Promise.all([
        apiGet<{ items: Source[] }>("/api/content/sources"),
        apiGet<{ items: FormatItem[] }>("/api/content/formats"),
        apiGet<{ items: Draft[] }>("/api/content/drafts"),
        apiGet<{ items: CalEntry[] }>("/api/content/calendar"),
        apiGet<{ items: StylePreset[] }>("/api/content/style-presets"),
      ]);
      setSources(s.items || []);
      setFormats(f.items || []);
      setDrafts(d.items || []);
      setCalendar(c.items || []);
      setPresets(sp.items || []);
    } catch (e) {
      setMsg(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <PageShell
      title="Content Engine"
      description="Sources, templates, AI content generation, video scripts, calendar."
      actions={
        <button type="button" className="btn-secondary" onClick={refresh} disabled={loading}>
          Refresh
        </button>
      }
    >
      {msg && (
        <div className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] px-4 py-2 text-sm text-[var(--text-secondary)]">
          {msg}
          <button
            type="button"
            className="ml-3 text-xs text-[var(--text-muted)] hover:underline"
            onClick={() => setMsg(null)}
          >
            dismiss
          </button>
        </div>
      )}

      <Tabs tabs={TABS} active={tab} onChange={setTab} />

      {loading ? (
        <LoadingSpinner />
      ) : (
        <div className="mt-4">
          {tab === "sources" && <SourcesTab sources={sources} setMsg={setMsg} refresh={refresh} />}
          {tab === "templates" && <TemplatesTab presets={presets} setMsg={setMsg} refresh={refresh} />}
          {tab === "create" && (
            <CreatePostTab sources={sources} formats={formats} presets={presets} setMsg={setMsg} refresh={refresh} />
          )}
          {tab === "posts" && <MyPostsTab drafts={drafts} setMsg={setMsg} refresh={refresh} />}
          {tab === "video" && <VideoTab drafts={drafts} setMsg={setMsg} refresh={refresh} />}
          {tab === "calendar" && <CalendarTab calendar={calendar} drafts={drafts} setMsg={setMsg} refresh={refresh} />}
        </div>
      )}
    </PageShell>
  );
}
