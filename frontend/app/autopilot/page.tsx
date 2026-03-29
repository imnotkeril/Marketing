"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { PageShell } from "@/components/PageShell";
import { apiGet, apiPost, apiPostEmpty, apiPut } from "@/lib/api";

type Task = {
  id: string;
  task_type: string;
  status: string;
  approval_required: boolean;
  created_at?: string | null;
};

type Decision = {
  id: string;
  decision_type: string;
  explanation: string | null;
  agent?: string | null;
  action?: string | null;
  requires_approval?: boolean;
  approval_status?: string | null;
  confidence?: number | null;
  created_at?: string | null;
};

type AgentStatus = {
  is_active?: boolean;
  mode?: string;
  budget_monthly_usd?: number | null;
  last_daily_cycle_at?: string | null;
  goals?: Record<string, unknown> | null;
  agents?: Record<string, string>;
};

type Performance = {
  pipeline?: { value_usd?: number; open_deals?: number; coverage_vs_goal?: number | null };
  sales?: { win_rate_30d?: number | null };
  outreach?: { reply_rate?: number | null; sent?: number; replied?: number };
};

function agentDot(status: string | undefined) {
  if (status === "ok") return "bg-emerald-500";
  if (status === "paused") return "bg-amber-500";
  return "bg-zinc-400";
}

export default function AutopilotPage() {
  const [cfg, setCfg] = useState<{
    mode?: string;
    is_active?: boolean;
    goals?: Record<string, unknown> | null;
    budget_monthly_usd?: number | null;
    constraints?: Record<string, unknown> | null;
  } | null>(null);
  const [statusPayload, setStatusPayload] = useState<AgentStatus | null>(null);
  const [perf, setPerf] = useState<Performance | null>(null);
  const [goalsJson, setGoalsJson] = useState("{}");
  const [budget, setBudget] = useState("");
  const [mode, setMode] = useState("semi");
  const [active, setActive] = useState(false);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [plan, setPlan] = useState<Record<string, unknown> | null>(null);
  const [weeklyMd, setWeeklyMd] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [c, t, st, p, dec, wr] = await Promise.all([
        apiGet<{
          mode?: string;
          is_active?: boolean;
          goals?: Record<string, unknown> | null;
          budget_monthly_usd?: number | null;
          constraints?: Record<string, unknown> | null;
        }>("/api/autopilot/config"),
        apiGet<{ items: Task[] }>("/api/autopilot/tasks?status=pending"),
        apiGet<AgentStatus>("/api/autopilot/status"),
        apiGet<Performance>("/api/autopilot/performance"),
        apiGet<{ items: Decision[] }>("/api/autopilot/decisions?limit=30"),
        apiGet<{ content?: string }>("/api/autopilot/report/weekly").catch(() => ({ content: null })),
      ]);
      setCfg(c);
      setMode(c.mode || "semi");
      setActive(!!c.is_active);
      setGoalsJson(JSON.stringify(c.goals || { monthly_pipeline_usd: 50000 }, null, 2));
      setBudget(c.budget_monthly_usd != null ? String(c.budget_monthly_usd) : "");
      setTasks(t.items || []);
      setStatusPayload(st);
      setPerf(p);
      setDecisions(dec.items || []);
      setWeeklyMd(wr.content ?? null);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const pendingDecisions = useMemo(
    () => decisions.filter((d) => d.requires_approval && d.approval_status === "pending"),
    [decisions],
  );

  const todayPlanSteps = useMemo(() => {
    const last = statusPayload?.last_daily_cycle_at;
    const lines = [
      { t: "08:00", label: "Intelligence / triggers sync", done: !!last },
      { t: "09:00", label: "Outreach queue & sequences", done: !!last },
      { t: "10:00", label: "Content calendar (M4)", done: false },
      { t: "14:00", label: "Pipeline deal scores & tasks", done: !!last },
      { t: "18:00", label: "Analytics snapshot", done: !!perf },
    ];
    return lines;
  }, [statusPayload?.last_daily_cycle_at, perf]);

  async function saveConfig() {
    setBusy("save");
    setError(null);
    try {
      let goals: Record<string, unknown> = {};
      try {
        goals = JSON.parse(goalsJson) as Record<string, unknown>;
      } catch {
        throw new Error("Goals: invalid JSON");
      }
      await apiPut("/api/autopilot/config", {
        goals,
        budget_monthly_usd: budget ? Number(budget) : null,
        mode,
        is_active: active,
      });
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function doStart() {
    setBusy("start");
    setError(null);
    try {
      await apiPostEmpty("/api/autopilot/start");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function doPause() {
    setBusy("pause");
    setError(null);
    try {
      await apiPostEmpty("/api/autopilot/pause");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function runDaily() {
    setBusy("daily");
    setError(null);
    setPlan(null);
    try {
      const r = await apiPost<Record<string, unknown>>("/api/autopilot/daily-cycle", {});
      setPlan(r);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function approveTask(id: string) {
    setBusy(id);
    setError(null);
    try {
      await apiPost(`/api/autopilot/tasks/${id}/approve`, {});
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function approveDecision(id: string) {
    setBusy(`d-${id}`);
    setError(null);
    try {
      await apiPost(`/api/autopilot/decisions/${id}/approve`, {});
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function rejectDecision(id: string) {
    setBusy(`dr-${id}`);
    setError(null);
    try {
      await apiPost(`/api/autopilot/decisions/${id}/reject`, {});
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function resetCircuitBreaker() {
    setBusy("cb");
    setError(null);
    try {
      await apiPostEmpty("/api/autopilot/circuit-breaker/reset");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function spawnTask() {
    setBusy("spawn");
    setError(null);
    try {
      await apiPost("/api/autopilot/tasks", { task_type: "manual_review", payload: { source: "ui" } });
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  const monthlyBudget = cfg?.budget_monthly_usd ?? null;
  const coverage = perf?.pipeline?.coverage_vs_goal;
  const coverageBarPct =
    coverage != null && typeof coverage === "number" ? Math.min(100, Math.round(coverage * 100)) : 0;

  return (
    <PageShell
      title="APEX Auto-Pilot"
      description="Control Center — goals, daily cycle, approvals, KPI, and agent status (M6)."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {statusPayload?.is_active ? (
            <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
              ● ACTIVE
            </span>
          ) : (
            <span className="rounded-full bg-zinc-500/15 px-3 py-1 text-xs font-medium text-[var(--text-secondary)]">○ PAUSED</span>
          )}
          <button type="button" className="btn-secondary text-sm" onClick={load} disabled={loading}>
            Refresh
          </button>
          {statusPayload?.is_active ? (
            <button type="button" className="btn-secondary text-sm" disabled={busy === "pause"} onClick={doPause}>
              Pause
            </button>
          ) : (
            <button type="button" className="btn-primary text-sm" disabled={busy === "start"} onClick={doStart}>
              Start
            </button>
          )}
        </div>
      }
    >
      {error && (
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-3 text-sm text-[var(--danger)]">
          {error}
        </div>
      )}

      {loading && !cfg ? (
        <LoadingSpinner />
      ) : (
        <>
          <div className="grid gap-6 xl:grid-cols-3">
            <section className="card space-y-3 p-5 xl:col-span-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--accent)]">Today&apos;s plan</h3>
              <ul className="space-y-2 text-sm">
                {todayPlanSteps.map((s) => (
                  <li
                    key={s.t + s.label}
                    className="flex gap-3 rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] px-3 py-2"
                  >
                    <span className="font-mono text-xs text-[var(--text-muted)]">{s.t}</span>
                    <span className="text-[var(--text-secondary)]">{s.done ? "✅" : "⏳"}</span>
                    <span className="text-[var(--text-primary)]">{s.label}</span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-[var(--text-muted)]">
                Last daily cycle: {statusPayload?.last_daily_cycle_at || "—"} (run cycle to refresh orchestration state)
              </p>
            </section>

            <section className="card space-y-3 p-5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--accent)]">KPI (live)</h3>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <dt className="text-[var(--text-muted)]">Pipeline</dt>
                <dd className="font-mono text-right">
                  {perf?.pipeline?.value_usd != null ? `$${Math.round(perf.pipeline.value_usd).toLocaleString()}` : "—"}
                </dd>
                <dt className="text-[var(--text-muted)]">Open deals</dt>
                <dd className="font-mono text-right">{perf?.pipeline?.open_deals ?? "—"}</dd>
                <dt className="text-[var(--text-muted)]">Reply rate</dt>
                <dd className="font-mono text-right">
                  {perf?.outreach?.reply_rate != null ? `${(perf.outreach.reply_rate * 100).toFixed(1)}%` : "—"}
                </dd>
                <dt className="text-[var(--text-muted)]">Win rate 30d</dt>
                <dd className="font-mono text-right">
                  {perf?.sales?.win_rate_30d != null ? `${(perf.sales.win_rate_30d * 100).toFixed(1)}%` : "—"}
                </dd>
              </dl>
            </section>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <section className="card space-y-3 p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--accent)]">
                  Pending approvals ({pendingDecisions.length + tasks.filter((t) => t.approval_required && t.status === "pending").length})
                </h3>
              </div>
              {pendingDecisions.length === 0 &&
              tasks.filter((t) => t.approval_required && t.status === "pending").length === 0 ? (
                <p className="text-sm text-[var(--text-secondary)]">No pending items. Semi mode can require approval on high-impact actions.</p>
              ) : (
                <div className="space-y-3">
                  {pendingDecisions.map((d) => (
                    <div
                      key={d.id}
                      className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-3 text-sm"
                    >
                      <p className="font-medium text-[var(--text-primary)]">{d.decision_type}</p>
                      <p className="mt-1 text-[var(--text-secondary)] line-clamp-3">{d.explanation}</p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <button
                          type="button"
                          className="btn-primary py-1 text-xs"
                          disabled={busy === `d-${d.id}`}
                          onClick={() => approveDecision(d.id)}
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          className="btn-secondary py-1 text-xs"
                          disabled={busy === `dr-${d.id}`}
                          onClick={() => rejectDecision(d.id)}
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  ))}
                  {tasks
                    .filter((t) => t.approval_required && t.status === "pending")
                    .map((t) => (
                      <div
                        key={t.id}
                        className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-3 text-sm"
                      >
                        <p className="font-mono text-xs text-[var(--accent)]">{t.task_type}</p>
                        <button
                          type="button"
                          className="btn-primary mt-2 py-1 text-xs"
                          disabled={busy === t.id}
                          onClick={() => approveTask(t.id)}
                        >
                          Approve task
                        </button>
                      </div>
                    ))}
                </div>
              )}
            </section>

            <section className="card space-y-4 p-5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--accent)]">Budget & coverage</h3>
              <div>
                <div className="mb-1 flex justify-between text-xs text-[var(--text-muted)]">
                  <span>Pipeline vs monthly goal (from goals JSON)</span>
                  <span>{coverage != null ? `${coverage.toFixed(2)}×` : "—"}</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                  <div
                    className="h-full rounded-full bg-[var(--accent)] transition-all"
                    style={{ width: `${coverageBarPct}%` }}
                  />
                </div>
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Monthly spend cap: {monthlyBudget != null ? `$${monthlyBudget.toLocaleString()}` : "not set"} — enforce via constraints / future spend tracking.
              </p>
              <button type="button" className="btn-secondary text-xs" disabled={busy === "cb"} onClick={resetCircuitBreaker}>
                {busy === "cb" ? "…" : "Reset circuit breakers"}
              </button>
            </section>
          </div>

          <section className="card mt-6 space-y-3 p-5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--accent)]">Agent status</h3>
            <div className="flex flex-wrap gap-3 text-sm">
              {Object.entries(statusPayload?.agents || {}).map(([name, st]) => (
                <span key={name} className="inline-flex items-center gap-2 rounded-full border border-[var(--border-default)] px-3 py-1">
                  <span className={`h-2 w-2 rounded-full ${agentDot(st)}`} />
                  <span className="capitalize text-[var(--text-primary)]">{name.replace(/_/g, " ")}</span>
                  <span className="text-xs text-[var(--text-muted)]">{st}</span>
                </span>
              ))}
            </div>
          </section>

          <div className="mt-8 grid gap-8 lg:grid-cols-2">
            <section className="card space-y-4 p-6">
              <h3 className="text-sm font-medium text-[var(--accent)]">Configuration</h3>
              <label className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
                <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
                Auto-Pilot active (also use Start/Pause above)
              </label>
              <label className="text-xs text-[var(--text-secondary)]">
                Mode
                <select className="input mt-1 w-full px-3 py-2 text-sm" value={mode} onChange={(e) => setMode(e.target.value)}>
                  <option value="semi">Semi (with approvals)</option>
                  <option value="full">Full (use with care)</option>
                </select>
              </label>
              <label className="text-xs text-[var(--text-secondary)]">
                Budget / month, USD
                <input
                  className="input mt-1 w-full px-3 py-2 font-mono text-sm"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="5000"
                />
              </label>
              <label className="text-xs text-[var(--text-secondary)]">
                Goals (JSON)
                <textarea
                  className="input mt-1 min-h-[140px] w-full px-3 py-2 font-mono text-xs"
                  value={goalsJson}
                  onChange={(e) => setGoalsJson(e.target.value)}
                />
              </label>
              <button type="button" className="btn-primary" disabled={busy === "save"} onClick={saveConfig}>
                {busy === "save" ? "Saving…" : "Save config"}
              </button>
            </section>

            <section className="card space-y-4 p-6">
              <h3 className="text-sm font-medium text-[var(--accent)]">Daily cycle</h3>
              <p className="text-sm text-[var(--text-secondary)]">
                LangGraph: summarize → plan. Live state from M1–M5 is injected; decision logged to the decision log.
              </p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-primary" disabled={busy === "daily"} onClick={runDaily}>
                  {busy === "daily" ? "Running…" : "Run daily cycle"}
                </button>
                <button type="button" className="btn-secondary" disabled={busy === "spawn"} onClick={spawnTask}>
                  Add sample task
                </button>
              </div>
              {plan ? (
                <div className="space-y-3 rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-4 text-sm">
                  <p>
                    <span className="text-[var(--text-muted)]">Summary</span>
                    <br />
                    <span className="text-[var(--text-primary)]">{String(plan.state_summary || "—")}</span>
                  </p>
                  <p>
                    <span className="text-[var(--text-muted)]">Daily plan</span>
                    <br />
                    <span className="leading-relaxed text-[var(--text-secondary)]">{String(plan.daily_plan || "—")}</span>
                  </p>
                  {Array.isArray(plan.decisions) ? (
                    <div>
                      <p className="text-xs uppercase text-[var(--text-muted)]">Decisions</p>
                      <ul className="mt-1 list-inside list-disc text-[var(--text-secondary)]">
                        {(plan.decisions as { action?: string; reason?: string }[]).map((d, i) => (
                          <li key={i}>
                            {d.action}: {d.reason}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="text-xs text-[var(--text-muted)]">Run the cycle to see the plan output.</p>
              )}
            </section>
          </div>

          {weeklyMd ? (
            <section className="card mt-8 space-y-2 p-6">
              <h3 className="text-sm font-medium text-[var(--accent)]">Weekly report</h3>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-[var(--bg-elevated)] p-4 font-mono text-xs text-[var(--text-secondary)]">
                {weeklyMd}
              </pre>
            </section>
          ) : null}

          <section className="mt-8 space-y-3">
            <h3 className="text-sm font-medium text-[var(--accent)]">Recent decisions</h3>
            {decisions.length === 0 ? (
              <EmptyState title="No decisions yet" hint="Run daily cycle to append to the decision log." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Type</th>
                      <th>Agent</th>
                      <th>When</th>
                    </tr>
                  </thead>
                  <tbody>
                    {decisions.slice(0, 15).map((d) => (
                      <tr key={d.id}>
                        <td className="font-mono text-xs">{d.decision_type}</td>
                        <td className="text-xs">{d.agent || "—"}</td>
                        <td className="text-xs text-[var(--text-muted)]">{d.created_at || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </PageShell>
  );
}
