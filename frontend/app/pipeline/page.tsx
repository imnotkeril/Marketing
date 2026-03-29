"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { Modal } from "@/components/Modal";
import { PageShell } from "@/components/PageShell";
import { Tabs } from "@/components/Tabs";
import { apiGet, apiPost, apiPut } from "@/lib/api";
import { forecastLabel, stageLabel } from "@/lib/labels";

type Deal = {
  id: string;
  name: string;
  stage: string;
  deal_score: number;
  value: number | null;
  company_id?: string | null;
};

type Forecast = Record<string, number>;

type TaskRow = {
  id: string;
  deal_id: string | null;
  deal_name: string | null;
  title: string;
  due_date: string | null;
  priority: string;
  owner?: string | null;
  overdue: boolean;
};

type ActivityRow = {
  id: string;
  type: string;
  title: string;
  ai_summary?: string | null;
  ai_extracted_info?: Record<string, unknown> | null;
  created_at?: string;
};

type StatsPayload = {
  win_rate_30d: number | null;
  closed_won_30d: number;
  closed_lost_30d: number;
  avg_deal_cycle_days: number | null;
  avg_won_deal_size: number | null;
  open_deals_by_stage: Record<string, { count: number; pct: number }>;
};

const STAGES = [
  "lead",
  "contacted",
  "engaged",
  "meeting_scheduled",
  "meeting_done",
  "proposal_sent",
  "negotiation",
  "closed_won",
  "closed_lost",
] as const;

const FORECAST_MONEY_KEYS = ["pipeline_value", "weighted_forecast", "ai_forecast", "committed_value", "best_case"] as const;

function scoreBadge(score: number) {
  if (score >= 80) return { emoji: "🟢", cls: "text-[var(--success)]", label: "Hot" };
  if (score >= 50) return { emoji: "🟡", cls: "text-[var(--warning)]", label: "Warm" };
  return { emoji: "🔴", cls: "text-[var(--danger)]", label: "Cold" };
}

export default function PipelinePage() {
  return (
    <Suspense
      fallback={
        <div className="py-12">
          <LoadingSpinner label="Loading pipeline…" />
        </div>
      }
    >
      <PipelinePageContent />
    </Suspense>
  );
}

function PipelinePageContent() {
  const searchParams = useSearchParams();
  const [tab, setTab] = useState("board");

  const [deals, setDeals] = useState<Deal[]>([]);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [stats, setStats] = useState<StatsPayload | null>(null);
  const [tasks, setTasks] = useState<TaskRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [filterStage, setFilterStage] = useState("");
  const [filterMinScore, setFilterMinScore] = useState("");

  const [newName, setNewName] = useState("New opportunity");
  const [newValue, setNewValue] = useState("10000");
  const [newStage, setNewStage] = useState<string>("lead");
  const [creating, setCreating] = useState(false);
  const [linkedCompanyId, setLinkedCompanyId] = useState<string | null>(null);

  const [detailOpen, setDetailOpen] = useState(false);
  const [detailDeal, setDetailDeal] = useState<Deal | null>(null);
  const [activities, setActivities] = useState<ActivityRow[]>([]);
  const [notesDraft, setNotesDraft] = useState("");
  const [notesBusy, setNotesBusy] = useState(false);

  useEffect(() => {
    const cid = searchParams.get("companyId");
    setLinkedCompanyId(cid);
    if (!cid) return;
    (async () => {
      try {
        const j = await apiGet<{ company?: { name?: string } }>(`/api/intelligence/${cid}`);
        if (j.company?.name) setNewName(`Opportunity — ${j.company.name}`);
      } catch {
        /* no intelligence */
      }
    })();
  }, [searchParams]);

  const dealsUrl = useCallback(() => {
    const qs = new URLSearchParams();
    if (filterStage) qs.set("stage", filterStage);
    if (filterMinScore.trim() !== "" && !Number.isNaN(Number(filterMinScore))) qs.set("min_deal_score", filterMinScore.trim());
    const q = qs.toString();
    return `/api/pipeline/deals${q ? `?${q}` : ""}`;
  }, [filterStage, filterMinScore]);

  const loadCore = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [d, f] = await Promise.all([apiGet<{ items: Deal[] }>(dealsUrl()), apiGet<Forecast>("/api/pipeline/forecast")]);
      setDeals(d.items || []);
      setForecast(f);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [dealsUrl]);

  const loadStats = useCallback(async () => {
    try {
      const s = await apiGet<StatsPayload>("/api/pipeline/stats");
      setStats(s);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      const r = await apiGet<{ items: TaskRow[] }>("/api/pipeline/tasks");
      setTasks(r.items || []);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    loadCore();
  }, [loadCore]);

  useEffect(() => {
    if (tab === "stats") void loadStats();
    if (tab === "today") void loadTasks();
  }, [tab, loadStats, loadTasks]);

  async function createDeal() {
    setCreating(true);
    setError(null);
    try {
      const v = parseFloat(newValue.replace(/,/g, ""));
      await apiPost("/api/pipeline/deals", {
        name: newName,
        stage: newStage,
        value: Number.isFinite(v) ? v : null,
        currency: "USD",
        source: linkedCompanyId ? "intelligence" : "ui",
        company_id: linkedCompanyId || undefined,
      });
      await loadCore();
    } catch (e) {
      setError(String(e));
    } finally {
      setCreating(false);
    }
  }

  async function moveDeal(dealId: string, stage: string) {
    setBusyId(dealId);
    setError(null);
    try {
      await apiPut(`/api/pipeline/deals/${dealId}/stage`, { stage });
      await loadCore();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusyId(null);
    }
  }

  async function openDetail(d: Deal) {
    setDetailDeal(d);
    setDetailOpen(true);
    setNotesDraft("");
    setError(null);
    try {
      const r = await apiGet<{ items: ActivityRow[] }>(`/api/pipeline/deals/${d.id}/activities`);
      setActivities(r.items || []);
    } catch (e) {
      setError(String(e));
      setActivities([]);
    }
  }

  async function submitNotes() {
    if (!detailDeal || notesDraft.trim().length < 3) return;
    setNotesBusy(true);
    setError(null);
    try {
      await apiPost(`/api/pipeline/deals/${detailDeal.id}/notes`, { raw_notes: notesDraft.trim() });
      setNotesDraft("");
      const r = await apiGet<{ items: ActivityRow[] }>(`/api/pipeline/deals/${detailDeal.id}/activities`);
      setActivities(r.items || []);
      await loadCore();
      const updated = await apiGet<Deal>(`/api/pipeline/deals/${detailDeal.id}`);
      setDetailDeal({
        id: updated.id,
        name: updated.name,
        stage: updated.stage,
        deal_score: updated.deal_score,
        value: updated.value,
        company_id: updated.company_id,
      });
    } catch (e) {
      setError(String(e));
    } finally {
      setNotesBusy(false);
    }
  }

  async function completeTask(id: string) {
    setBusyId(id);
    try {
      await apiPut(`/api/pipeline/tasks/${id}/done`, {});
      await loadTasks();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusyId(null);
    }
  }

  const byStage = Object.fromEntries(STAGES.map((s) => [s, deals.filter((x) => x.stage === s)]));

  return (
    <PageShell
      title="Pipeline CRM"
      description="M5: Kanban, meeting notes → AI + tasks, forecast with deal-score multiplier, Today tasks."
      actions={
        <button type="button" className="btn-secondary" onClick={() => loadCore()} disabled={loading}>
          Refresh
        </button>
      }
    >
      <Tabs
        tabs={[
          { id: "board", label: "Kanban" },
          { id: "today", label: "Today" },
          { id: "forecast", label: "Forecast" },
          { id: "stats", label: "Stats" },
        ]}
        active={tab}
        onChange={setTab}
      />

      <div className="mt-6 space-y-8">
        {error && (
          <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-3 text-sm text-[var(--danger)]">
            {error}
          </div>
        )}

        {tab === "board" && (
          <>
            <section className="card space-y-4 p-6">
              <h3 className="text-sm font-medium text-[var(--accent)]">Filters (§7)</h3>
              <div className="flex flex-wrap gap-3">
                <select
                  className="input px-3 py-2 text-sm"
                  value={filterStage}
                  onChange={(e) => setFilterStage(e.target.value)}
                >
                  <option value="">All stages</option>
                  {STAGES.map((s) => (
                    <option key={s} value={s}>
                      {stageLabel(s)}
                    </option>
                  ))}
                </select>
                <input
                  className="input w-32 px-3 py-2 font-mono text-sm"
                  placeholder="Min score"
                  value={filterMinScore}
                  onChange={(e) => setFilterMinScore(e.target.value)}
                />
                <button type="button" className="btn-secondary text-sm" onClick={() => loadCore()}>
                  Apply
                </button>
              </div>
            </section>

            <section className="card space-y-4 p-6">
              <h3 className="text-sm font-medium text-[var(--accent)]">New deal</h3>
              <div className="grid gap-3 md:grid-cols-4">
                <input
                  className="input px-3 py-2 text-sm md:col-span-2"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="Name"
                />
                <input
                  className="input px-3 py-2 font-mono text-sm"
                  value={newValue}
                  onChange={(e) => setNewValue(e.target.value)}
                  placeholder="Value USD"
                />
                <select className="input px-3 py-2 text-sm" value={newStage} onChange={(e) => setNewStage(e.target.value)}>
                  {STAGES.map((s) => (
                    <option key={s} value={s}>
                      {stageLabel(s)}
                    </option>
                  ))}
                </select>
              </div>
              <button type="button" className="btn-primary" disabled={creating} onClick={createDeal}>
                {creating ? "Creating…" : "Add deal"}
              </button>
              <p className="text-xs text-[var(--text-muted)]">
                {linkedCompanyId
                  ? `Linked company ${linkedCompanyId} (from Intelligence / Prospecting).`
                  : "Open with ?companyId= to attach a company."}
              </p>
            </section>

            <section className="space-y-3">
              <h3 className="text-sm font-medium text-[var(--accent)]">Kanban (§8)</h3>
              {loading && !deals.length ? <LoadingSpinner label="Loading deals…" /> : null}
              <div className="flex gap-4 overflow-x-auto pb-3 pt-1 [scrollbar-color:var(--border-default)_transparent]">
                {STAGES.map((s) => (
                  <div key={s} className="flex w-[240px] shrink-0 flex-col rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)]/80">
                    <div className="border-b border-[var(--border-default)] px-3 py-2">
                      <p className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">{stageLabel(s)}</p>
                      <p className="font-mono text-[10px] text-[var(--text-muted)]">{byStage[s]?.length ?? 0} deals</p>
                    </div>
                    <div className="flex flex-1 flex-col gap-2 p-2">
                      {(byStage[s] || []).length === 0 ? (
                        <p className="px-1 py-4 text-center text-[10px] leading-relaxed text-[var(--text-muted)]">Empty</p>
                      ) : (
                        (byStage[s] || []).map((d) => {
                          const sc = scoreBadge(d.deal_score);
                          return (
                            <div key={d.id} className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-3 text-sm shadow-sm">
                              <button type="button" className="w-full text-left" onClick={() => openDetail(d)}>
                                <p className="font-medium leading-snug hover:text-[var(--accent)]">{d.name}</p>
                              </button>
                              <p className="mt-1 font-mono text-xs text-[var(--accent)]">
                                ${d.value != null ? Number(d.value).toLocaleString() : "—"}
                              </p>
                              <p className={`text-xs ${sc.cls}`}>
                                {sc.emoji} {sc.label} · {d.deal_score}
                              </p>
                              {d.company_id ? (
                                <Link href={`/companies/${d.company_id}`} className="mt-1 inline-block text-xs text-[var(--accent)] hover:underline">
                                  Company
                                </Link>
                              ) : null}
                              <div className="mt-2 flex flex-wrap gap-1">
                                {STAGES.filter((x) => x !== s).map((target) => (
                                  <button
                                    key={target}
                                    type="button"
                                    disabled={busyId === d.id}
                                    className="rounded border border-[var(--border-default)] px-1.5 py-0.5 text-[10px] text-[var(--text-secondary)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                                    onClick={() => moveDeal(d.id, target)}
                                    title={`Move to ${stageLabel(target)}`}
                                  >
                                    → {stageLabel(target).split(" ")[0]}
                                  </button>
                                ))}
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        {tab === "today" && (
          <section className="card p-6">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-medium text-[var(--accent)]">Tasks due today or overdue (§7)</h3>
              <button type="button" className="btn-secondary text-sm" onClick={() => loadTasks()}>
                Refresh
              </button>
            </div>
            {tasks.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No pending tasks in this window.</p>
            ) : (
              <ul className="space-y-2">
                {tasks.map((t) => (
                  <li
                    key={t.id}
                    className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm ${
                      t.overdue ? "border-[var(--danger)]/40 bg-[var(--danger)]/5" : "border-[var(--border-default)]"
                    }`}
                  >
                    <div>
                      <p className="font-medium">{t.title}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {t.deal_name || t.deal_id || "—"} · due {t.due_date || "—"}{t.owner ? ` · ${t.owner}` : ""}
                      </p>
                    </div>
                    <button type="button" className="btn-primary text-xs" disabled={busyId === t.id} onClick={() => completeTask(t.id)}>
                      Done
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tab === "forecast" && (
          <section className="space-y-4">
            {loading || !forecast ? (
              <LoadingSpinner />
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {FORECAST_MONEY_KEYS.map((k) => (
                    <div key={k} className="card p-5">
                      <p className="text-xs font-medium uppercase tracking-wide text-[var(--text-secondary)]">{forecastLabel(k)}</p>
                      <p className="mt-2 font-mono text-3xl text-[var(--accent)]">
                        ${(forecast[k] as number)?.toLocaleString(undefined, { maximumFractionDigits: 0 }) ?? 0}
                      </p>
                    </div>
                  ))}
                </div>
                <div className="card p-5">
                  <p className="text-xs font-medium uppercase text-[var(--text-secondary)]">{forecastLabel("open_deals")}</p>
                  <p className="mt-2 font-mono text-3xl text-[var(--accent)]">{forecast.open_deals ?? 0}</p>
                </div>
              </>
            )}
          </section>
        )}

        {tab === "stats" && (
          <section className="card space-y-4 p-6">
            <button type="button" className="btn-secondary text-sm" onClick={() => loadStats()}>
              Refresh stats
            </button>
            {!stats ? (
              <LoadingSpinner />
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Win rate (30d)</p>
                    <p className="font-mono text-2xl">{stats.win_rate_30d != null ? `${(stats.win_rate_30d * 100).toFixed(1)}%` : "—"}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Won / Lost (30d)</p>
                    <p className="font-mono text-2xl">
                      {stats.closed_won_30d} / {stats.closed_lost_30d}
                    </p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Avg cycle (days)</p>
                    <p className="font-mono text-2xl">{stats.avg_deal_cycle_days ?? "—"}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Avg won size</p>
                    <p className="font-mono text-2xl">${stats.avg_won_deal_size?.toLocaleString() ?? "—"}</p>
                  </div>
                </div>
                <h4 className="text-sm font-medium text-[var(--accent)]">Open deals by stage</h4>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Stage</th>
                        <th>Count</th>
                        <th>Share</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(stats.open_deals_by_stage).map(([st, v]) => (
                        <tr key={st}>
                          <td>{stageLabel(st)}</td>
                          <td>{v.count}</td>
                          <td>{(v.pct * 100).toFixed(1)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>
        )}
      </div>

      <Modal open={detailOpen} onClose={() => setDetailOpen(false)} title={detailDeal?.name || "Deal"} wide>
        {detailDeal ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2 text-sm">
              <span className={scoreBadge(detailDeal.deal_score).cls}>
                {scoreBadge(detailDeal.deal_score).emoji} Score {detailDeal.deal_score}
              </span>
              <span className="text-[var(--text-muted)]">Stage: {stageLabel(detailDeal.stage)}</span>
              {detailDeal.company_id ? (
                <Link href={`/companies/${detailDeal.company_id}`} className="text-[var(--accent)] hover:underline">
                  Company card
                </Link>
              ) : null}
            </div>

            <div>
              <h4 className="text-xs font-medium uppercase text-[var(--accent)]">Meeting notes (§3)</h4>
              <textarea
                className="input mt-2 min-h-[100px] w-full px-3 py-2 text-sm"
                placeholder="Raw notes from the call…"
                value={notesDraft}
                onChange={(e) => setNotesDraft(e.target.value)}
              />
              <button type="button" className="btn-primary mt-2 text-sm" disabled={notesBusy || notesDraft.trim().length < 3} onClick={submitNotes}>
                {notesBusy ? "Processing…" : "Run AI on notes"}
              </button>
            </div>

            <div>
              <h4 className="text-xs font-medium uppercase text-[var(--accent)]">Activity timeline</h4>
              <ul className="mt-2 max-h-64 space-y-3 overflow-y-auto text-sm">
                {activities.map((a) => (
                  <li key={a.id} className="border-b border-[var(--border-default)] pb-2">
                    <p className="font-medium">{a.title}</p>
                    <p className="text-xs text-[var(--text-muted)]">{a.created_at}</p>
                    {a.ai_summary ? <p className="mt-1 text-[var(--text-secondary)]">{a.ai_summary}</p> : null}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}
      </Modal>
    </PageShell>
  );
}
