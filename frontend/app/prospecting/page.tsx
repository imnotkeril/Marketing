"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { Modal } from "@/components/Modal";
import { PageShell } from "@/components/PageShell";
import { apiGet, apiPost, apiPut } from "@/lib/api";

type ICPRow = {
  id: string;
  name: string;
  is_active: boolean;
  created_from?: string | null;
  parameters?: Record<string, unknown>;
};
type ListRow = { id: string; name: string; company_count: number; icp_id?: string | null };

type LeadRow = {
  company_id: string;
  name: string;
  domain?: string | null;
  industry?: string | null;
  size?: string | null;
  location?: string | null;
  country?: string | null;
  fit_score?: number | null;
  contact_score?: number | null;
  priority_score?: number | null;
  status?: string;
  notes?: string | null;
  last_trigger_title?: string | null;
  last_trigger_date?: string | null;
  trigger_count?: number;
};

const STATUS_OPTIONS = ["new", "contacted", "qualified", "rejected"] as const;

const STATUS_STYLES: Record<string, string> = {
  new: "bg-[var(--accent)]/15 text-[var(--accent)] border-[var(--accent)]/30",
  contacted: "bg-[var(--warning)]/15 text-[var(--warning)] border-[var(--warning)]/30",
  qualified: "bg-[var(--success)]/15 text-[var(--success)] border-[var(--success)]/30",
  rejected: "bg-[var(--danger)]/15 text-[var(--danger)] border-[var(--danger)]/30",
};

type IntelQuick = {
  contact_score?: number;
  contact_score_reason?: string | null;
  recommended_angle?: string | null;
  triggers?: { title?: string; type?: string; weight?: string; date?: string }[];
};

export default function ProspectingPage() {
  const [name, setName] = useState("My ICP");
  const [text, setText] = useState("B2B SaaS for sales teams in North America, 50-500 employees.");
  const [icpId, setIcpId] = useState<string | null>(null);
  const [icps, setIcps] = useState<ICPRow[]>([]);
  const [lists, setLists] = useState<ListRow[]>([]);
  const [selectedListId, setSelectedListId] = useState<string | null>(null);
  const [leads, setLeads] = useState<LeadRow[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const [filterStatus, setFilterStatus] = useState<string>("");
  const [filterIndustry, setFilterIndustry] = useState("");
  const [filterMinPriority, setFilterMinPriority] = useState("");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [previewIcpId, setPreviewIcpId] = useState<string | null>(null);

  const [quickOpen, setQuickOpen] = useState(false);
  const [quickId, setQuickId] = useState<string | null>(null);
  const [quickData, setQuickData] = useState<IntelQuick | null>(null);
  const [quickLoading, setQuickLoading] = useState(false);

  const loadIcps = useCallback(async () => {
    const r = await apiGet<{ items: ICPRow[] }>("/api/prospecting/icp");
    setIcps(r.items || []);
  }, []);

  const loadLists = useCallback(async () => {
    const r = await apiGet<{ items: ListRow[] }>("/api/prospecting/lists");
    setLists(r.items || []);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        await Promise.all([loadIcps(), loadLists()]);
      } catch (e) {
        setMsg({ type: "err", text: String(e) });
      }
    })();
  }, [loadIcps, loadLists]);

  async function loadLeadsForList(listId: string) {
    setBusy("leads");
    setMsg(null);
    setSelectedIds(new Set());
    try {
      const params = new URLSearchParams();
      if (filterStatus) params.set("status", filterStatus);
      const mp = filterMinPriority.trim();
      if (mp !== "" && !Number.isNaN(Number(mp))) params.set("min_priority", mp);
      const q = params.toString();
      const r = await apiGet<{ items: LeadRow[] }>(
        `/api/prospecting/lists/${listId}/companies${q ? `?${q}` : ""}`,
      );
      setLeads(r.items || []);
      setSelectedListId(listId);
    } catch (e) {
      setMsg({ type: "err", text: String(e) });
    } finally {
      setBusy(null);
    }
  }

  const filteredLeads = useMemo(() => {
    const q = filterIndustry.trim().toLowerCase();
    if (!q) return leads;
    return leads.filter((l) => (l.industry || "").toLowerCase().includes(q));
  }, [leads, filterIndustry]);

  async function createIcp() {
    setBusy("icp");
    setMsg(null);
    try {
      const r = await apiPost<{ id: string }>("/api/prospecting/icp", {
        name,
        product_or_icp_text: text,
        created_from: "description",
      });
      setIcpId(r.id);
      setMsg({ type: "ok", text: `ICP created. ID: ${r.id}` });
      await loadIcps();
    } catch (e) {
      setMsg({ type: "err", text: String(e) });
    } finally {
      setBusy(null);
    }
  }

  async function search() {
    const id = icpId || icps[0]?.id;
    if (!id) {
      setMsg({ type: "err", text: "Create or select an ICP in the table first." });
      return;
    }
    setBusy("search");
    setMsg(null);
    try {
      const r = await apiPost<{ lead_list_id: string; company_count: number }>(
        `/api/prospecting/icp/${id}/search`,
        { limit: 20 },
      );
      setMsg({
        type: "ok",
        text:
          r.company_count === 0
            ? "Search returned no companies (empty AI result). Try different wording or increase API limits."
            : `Search finished. Lead list ${r.lead_list_id}, companies: ${r.company_count}.`,
      });
      await loadLists();
      await loadLeadsForList(r.lead_list_id);
    } catch (e) {
      setMsg({ type: "err", text: String(e) });
    } finally {
      setBusy(null);
    }
  }

  async function updateLeadStatus(companyId: string, status: string) {
    if (!selectedListId) return;
    try {
      await apiPut(`/api/prospecting/lists/${selectedListId}/companies/${companyId}`, { status });
      setLeads((prev) => prev.map((x) => (x.company_id === companyId ? { ...x, status } : x)));
    } catch (e) {
      setMsg({ type: "err", text: String(e) });
    }
  }

  function toggleSelect(id: string) {
    setSelectedIds((prev) => {
      const n = new Set(prev);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  function selectAllVisible() {
    setSelectedIds(new Set(filteredLeads.map((x) => x.company_id)));
  }

  function clearSelection() {
    setSelectedIds(new Set());
  }

  async function openQuickView(companyId: string) {
    setQuickId(companyId);
    setQuickOpen(true);
    setQuickData(null);
    setQuickLoading(true);
    try {
      const j = await apiGet<IntelQuick>(`/api/intelligence/${companyId}`);
      setQuickData(j);
    } catch {
      setQuickData(null);
    } finally {
      setQuickLoading(false);
    }
  }

  function exportCsv() {
    const rows = filteredLeads;
    const header = ["name", "domain", "industry", "size", "fit_score", "contact_score", "priority_score", "status", "last_trigger_title", "last_trigger_date"];
    const lines = [header.join(",")].concat(
      rows.map((r) =>
        header
          .map((k) => {
            const v = (r as Record<string, unknown>)[k];
            const s = v == null ? "" : String(v);
            return s.includes(",") || s.includes('"') ? `"${s.replace(/"/g, '""')}"` : s;
          })
          .join(","),
      ),
    );
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `lead-list-${selectedListId || "export"}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const bulkOutreachHref =
    selectedIds.size > 0 ? `/outreach?companyIds=${Array.from(selectedIds).join(",")}` : null;

  const previewParams = icps.find((x) => x.id === previewIcpId)?.parameters;

  return (
    <PageShell
      title="ICP Builder & Prospecting"
      description="§3.1 Fit Score + §3.2 Priority (0.6×Fit + 0.4×Contact). Search runs Perplexity then parallel M1 intelligence. Default sort: Priority Score."
      actions={
        <>
          <button type="button" className="btn-secondary" disabled={!!busy} onClick={() => loadIcps().catch((e) => setMsg({ type: "err", text: String(e) }))}>
            Refresh ICPs
          </button>
          <button type="button" className="btn-secondary" disabled={!!busy} onClick={() => loadLists().catch((e) => setMsg({ type: "err", text: String(e) }))}>
            Refresh lists
          </button>
        </>
      }
    >
      {msg && (
        <div
          className={`rounded-lg border px-4 py-3 text-sm ${
            msg.type === "ok"
              ? "border-[var(--success)]/30 bg-[var(--success)]/10 text-[var(--success)]"
              : "border-[var(--danger)]/40 bg-[var(--danger)]/10 text-[var(--danger)]"
          }`}
        >
          {msg.text}
        </div>
      )}

      <div className="grid gap-8 lg:grid-cols-2">
        <section className="card space-y-4 p-6">
          <h3 className="text-sm font-medium text-[var(--accent)]">New ICP</h3>
          <input
            className="input w-full px-3 py-2 text-sm"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Profile name"
          />
          <textarea
            className="input min-h-[140px] w-full px-3 py-2 text-sm"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Describe your product and who you target…"
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-primary" disabled={!!busy} onClick={createIcp}>
              {busy === "icp" ? "Creating…" : "Create ICP"}
            </button>
            <button type="button" className="btn-secondary" disabled={!!busy} onClick={search}>
              {busy === "search" ? "Searching…" : "Search companies"}
            </button>
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            Select a row in Saved ICPs, then Search. Manual ICP JSON is supported via API (POST body.parameters).
          </p>
        </section>

        <section className="card p-0 overflow-hidden">
          <div className="border-b border-[var(--border-default)] px-4 py-3">
            <h3 className="text-sm font-medium text-[var(--accent)]">Saved ICPs</h3>
          </div>
          {icps.length === 0 ? (
            <div className="p-4">
              <EmptyState title="No ICPs yet" hint="Create a profile on the left—it will show up in this table." />
            </div>
          ) : (
            <div className="table-wrap border-0 rounded-none">
              <table>
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Source</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {icps.map((row) => (
                    <tr
                      key={row.id}
                      className={icpId === row.id ? "bg-[var(--accent)]/10" : "cursor-pointer hover:bg-[var(--bg-elevated)]"}
                      onClick={() => {
                        setIcpId(row.id);
                        setPreviewIcpId(row.id);
                      }}
                    >
                      <td className="font-medium">{row.name}</td>
                      <td className="text-[var(--text-secondary)]">{row.created_from || "—"}</td>
                      <td className="font-mono text-xs text-[var(--text-muted)]">{row.id.slice(0, 8)}…</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {previewParams && previewIcpId ? (
            <details className="border-t border-[var(--border-default)] px-4 py-3">
              <summary className="cursor-pointer text-xs font-medium text-[var(--accent)]">ICP parameters preview</summary>
              <pre className="mt-2 max-h-48 overflow-auto text-[10px] text-[var(--text-secondary)]">{JSON.stringify(previewParams, null, 2)}</pre>
            </details>
          ) : null}
        </section>
      </div>

      <section className="space-y-4">
        <h3 className="text-sm font-medium text-[var(--accent)]">Lead lists</h3>
        {lists.length === 0 ? (
          <EmptyState title="No lead lists" hint="Run Search companies after creating an ICP." />
        ) : (
          <div className="flex flex-wrap gap-2">
            {lists.map((l) => (
              <button
                key={l.id}
                type="button"
                className={`rounded-lg border px-3 py-2 text-sm ${
                  selectedListId === l.id
                    ? "border-[var(--accent)] bg-[var(--accent)]/15 text-[var(--accent)]"
                    : "border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                }`}
                onClick={() => loadLeadsForList(l.id)}
              >
                {l.name}{" "}
                <span className="font-mono text-xs opacity-70">({l.company_count})</span>
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h3 className="text-sm font-medium text-[var(--accent)]">Search results</h3>
          {busy === "leads" && <LoadingSpinner />}
        </div>

        {selectedListId ? (
          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)]/60 p-4">
            <label className="text-xs text-[var(--text-secondary)]">
              Status
              <select
                className="input mt-1 block px-2 py-1.5 text-sm"
                value={filterStatus}
                onChange={(e) => setFilterStatus(e.target.value)}
              >
                <option value="">All</option>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Min priority
              <input
                className="input mt-1 block w-24 px-2 py-1.5 font-mono text-sm"
                value={filterMinPriority}
                onChange={(e) => setFilterMinPriority(e.target.value)}
                placeholder="0–100"
              />
            </label>
            <label className="text-xs text-[var(--text-secondary)]">
              Industry contains
              <input
                className="input mt-1 block w-40 px-2 py-1.5 text-sm"
                value={filterIndustry}
                onChange={(e) => setFilterIndustry(e.target.value)}
                placeholder="filter client-side"
              />
            </label>
            <button type="button" className="btn-secondary text-sm" onClick={() => selectedListId && loadLeadsForList(selectedListId)}>
              Apply API filters
            </button>
          </div>
        ) : null}

        {selectedListId && filteredLeads.length === 0 && !busy ? (
          <EmptyState title="No companies in this list" hint="Run Search or relax filters." />
        ) : null}

        {filteredLeads.length > 0 ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="btn-secondary text-sm" onClick={selectAllVisible}>
                Select all (visible)
              </button>
              <button type="button" className="btn-secondary text-sm" onClick={clearSelection}>
                Clear selection
              </button>
              {bulkOutreachHref ? (
                <Link href={bulkOutreachHref} className="btn-primary text-sm">
                  Outreach ({selectedIds.size})
                </Link>
              ) : (
                <span className="text-xs text-[var(--text-muted)]">Select rows for bulk Outreach</span>
              )}
              <button type="button" className="btn-secondary text-sm" onClick={exportCsv}>
                Export CSV
              </button>
            </div>
            <div className="table-wrap overflow-x-auto">
              <table className="min-w-[880px]">
                <thead>
                  <tr>
                    <th className="w-10" />
                    <th>Company</th>
                    <th>Industry</th>
                    <th>Size</th>
                    <th>Fit</th>
                    <th>Contact</th>
                    <th>Priority</th>
                    <th>Last trigger</th>
                    <th>Status</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {filteredLeads.map((r) => (
                    <tr key={r.company_id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selectedIds.has(r.company_id)}
                          onChange={() => toggleSelect(r.company_id)}
                          aria-label={`Select ${r.name}`}
                        />
                      </td>
                      <td>
                        <p className="font-medium">{r.name}</p>
                        <p className="font-mono text-xs text-[var(--text-muted)]">{r.domain}</p>
                      </td>
                      <td className="max-w-[140px] truncate text-sm text-[var(--text-secondary)]">{r.industry || "—"}</td>
                      <td className="text-sm">{r.size || "—"}</td>
                      <td className="font-mono text-sm">{r.fit_score ?? "—"}</td>
                      <td className="font-mono text-sm">{r.contact_score ?? "—"}</td>
                      <td className="font-mono text-[var(--accent)]">{r.priority_score ?? "—"}</td>
                      <td className="max-w-[200px] text-xs text-[var(--text-secondary)]">
                        {r.last_trigger_title ? (
                          <>
                            <span className="block max-w-[200px]">{r.last_trigger_title}</span>
                            {r.last_trigger_date ? <span className="text-[var(--text-muted)]"> · {r.last_trigger_date}</span> : null}
                          </>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <select
                          className={`input rounded-full border px-2 py-1 text-[10px] uppercase ${STATUS_STYLES[r.status || "new"] || ""}`}
                          value={r.status || "new"}
                          onChange={(e) => updateLeadStatus(r.company_id, e.target.value)}
                        >
                          {STATUS_OPTIONS.map((s) => (
                            <option key={s} value={s}>
                              {s}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="whitespace-nowrap">
                        <button type="button" className="mr-2 text-xs text-[var(--accent)] hover:underline" onClick={() => openQuickView(r.company_id)}>
                          Quick view
                        </button>
                        <Link className="text-xs text-[var(--accent)] hover:underline" href={`/companies/${r.company_id}`}>
                          Card
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </section>

      <Modal open={quickOpen} onClose={() => setQuickOpen(false)} title="Company quick view" wide>
        {quickLoading ? (
          <div className="p-6">
            <LoadingSpinner label="Loading intelligence…" />
          </div>
        ) : quickData ? (
          <div className="space-y-4 p-6 pt-0">
            <p className="font-mono text-3xl text-[var(--accent)]">{quickData.contact_score ?? "—"}</p>
            {quickData.contact_score_reason ? <p className="text-sm text-[var(--text-secondary)]">{quickData.contact_score_reason}</p> : null}
            {quickData.recommended_angle ? <p className="text-sm">{quickData.recommended_angle}</p> : null}
            <div>
              <p className="text-xs uppercase text-[var(--text-muted)]">Triggers</p>
              <ul className="mt-2 space-y-2 text-sm">
                {(quickData.triggers || []).slice(0, 6).map((t, i) => (
                  <li key={i}>
                    <span className="text-[var(--text-muted)]">{t.weight}</span> · {t.title}
                  </li>
                ))}
              </ul>
            </div>
            {quickId ? (
              <Link href={`/companies/${quickId}`} className="btn-primary inline-block text-center text-sm">
                Open full card
              </Link>
            ) : null}
          </div>
        ) : (
          <p className="p-6 text-sm text-[var(--text-muted)]">No intelligence yet—run M1 for this company.</p>
        )}
      </Modal>
    </PageShell>
  );
}
