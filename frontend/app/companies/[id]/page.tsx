"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { PageShell } from "@/components/PageShell";
import { apiGet, apiPost, apiPostEmpty } from "@/lib/api";

type Intel = {
  company: {
    id?: string;
    name?: string;
    domain?: string | null;
    industry?: string | null;
    size?: string | null;
    location?: string | null;
    country?: string | null;
    linkedin_url?: string | null;
    twitter_handle?: string | null;
    description?: string | null;
  };
  contact_score: number;
  contact_score_reason?: string | null;
  recommended_angle?: string | null;
  trigger_summary?: string | null;
  triggers?: { type?: string; title?: string; weight?: string; source?: string; date?: string }[];
  key_people?: { name?: string; title?: string; linkedin?: string; recent_post?: string }[];
  recent_news?: { title?: string; date?: string; summary?: string; url?: string }[];
  funding_info?: Record<string, unknown> | null;
  social_mentions?: { platform?: string; text?: string; author?: string; date?: string }[];
  generated_at?: string;
};

function siteUrl(domain: string | null | undefined): string | null {
  if (!domain?.trim()) return null;
  const d = domain.trim();
  if (d.startsWith("http://") || d.startsWith("https://")) return d;
  return `https://${d}`;
}

function scoreEmoji(score: number): string {
  if (score >= 70) return "🟢";
  if (score >= 40) return "🟡";
  return "🔴";
}

export default function CompanyPage() {
  const params = useParams();
  const id = params.id as string;
  const [data, setData] = useState<Intel | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [pipelineBusy, setPipelineBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    const j = await apiGet<Intel>(`/api/intelligence/${id}`);
    setData(j);
  }, [id]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await load();
      } catch (e) {
        if (!cancelled) setErr(String(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  async function refresh() {
    setRefreshing(true);
    setErr(null);
    try {
      await apiPostEmpty(`/api/intelligence/${id}/refresh`);
      await load();
    } catch (e) {
      setErr(String(e));
    } finally {
      setRefreshing(false);
    }
  }

  async function addToPipeline() {
    if (!data?.company?.name) return;
    setPipelineBusy(true);
    setErr(null);
    try {
      await apiPost("/api/pipeline/deals", {
        name: `Opportunity — ${data.company.name}`,
        stage: "lead",
        company_id: id,
        source: "intelligence",
      });
    } catch (e) {
      setErr(String(e));
    } finally {
      setPipelineBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="py-12">
        <LoadingSpinner label="Loading company…" />
      </div>
    );
  }
  if (err && !data) {
    return (
      <PageShell title="Company" description="M1 Intelligence record.">
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 p-4 text-sm text-[var(--danger)]">
          {err}
          <p className="mt-2 text-xs text-[var(--text-secondary)]">
            Run analysis on the <Link href="/intelligence">Intelligence</Link> page first.
          </p>
        </div>
      </PageShell>
    );
  }
  if (!data) return null;

  const score = data.contact_score;
  const color =
    score >= 70 ? "text-[var(--success)]" : score >= 40 ? "text-[var(--warning)]" : "text-[var(--danger)]";
  const c = data.company;
  const domain = c.domain ?? null;
  const href = siteUrl(domain);
  const faviconSrc = domain
    ? `https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain.replace(/^https?:\/\//, ""))}&sz=64`
    : null;
  const locationLine = [c.location, c.country].filter(Boolean).join(", ") || null;

  return (
    <PageShell
      title={c.name || "Company"}
      description={locationLine ? `${c.industry || "—"} · ${c.size || "—"} · ${locationLine}` : `${c.industry || "Industry unknown"} · ${c.size || "Size unknown"}`}
      actions={
        <div className="flex flex-wrap gap-2 print:hidden">
          <button type="button" className="btn-primary" disabled={refreshing} onClick={refresh}>
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
          <Link href={`/outreach?companyId=${id}`} className="btn-primary text-center">
            Generate pitch
          </Link>
          <button type="button" className="btn-secondary" disabled={pipelineBusy} onClick={addToPipeline}>
            {pipelineBusy ? "Adding…" : "Add to Pipeline"}
          </button>
          <button type="button" className="btn-secondary" onClick={() => window.print()}>
            Export PDF
          </button>
          <Link href="/pipeline" className="btn-secondary">
            Pipeline
          </Link>
          <Link href="/intelligence" className="btn-secondary">
            New analysis
          </Link>
        </div>
      }
    >
      {err ? (
        <div className="mb-4 rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-3 py-2 text-sm text-[var(--danger)] print:hidden">
          {err}
        </div>
      ) : null}

      <header className="mb-8 flex flex-wrap items-start justify-between gap-6 border-b border-[var(--border-default)] pb-6">
        <div className="flex min-w-0 flex-1 gap-4">
          {faviconSrc ? (
            <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-lg border border-[var(--border-default)] bg-[var(--surface-elevated)]">
              {/* eslint-disable-next-line @next/next/no-img-element -- external favicon CDN */}
              <img src={faviconSrc} alt="" width={56} height={56} className="h-full w-full object-contain p-2" />
            </div>
          ) : null}
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold tracking-tight">{c.name}</h1>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {c.industry || "—"} · {c.size || "—"}
              {locationLine ? <span> · {locationLine}</span> : null}
            </p>
            {href ? (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-block font-mono text-sm text-[var(--accent)] hover:underline"
              >
                {domain}
              </a>
            ) : (
              <p className="mt-2 font-mono text-xs text-[var(--text-muted)]">{domain || "—"}</p>
            )}
            {c.description ? <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[var(--text-secondary)]">{c.description}</p> : null}
            {data.generated_at ? (
              <p className="mt-3 text-xs text-[var(--text-muted)]">Last updated: {data.generated_at}</p>
            ) : null}
          </div>
        </div>
        <div className="text-right print:text-left">
          <p className="text-xs uppercase tracking-wide text-[var(--text-secondary)]">Contact score</p>
          <p className={`font-mono text-5xl ${color}`} title="Contact score: 70+ favorable, 40–69 mixed, under 40 cold">
            <span className="mr-1 align-middle text-3xl">{scoreEmoji(score)}</span>
            <span className="align-middle">{score}</span>
          </p>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <h3 className="text-sm font-medium text-[var(--accent)]">Triggers</h3>
          {data.trigger_summary ? (
            <p className="mt-2 text-sm text-[var(--text-secondary)]">{data.trigger_summary}</p>
          ) : null}
          <ul className="mt-3 space-y-3">
            {(data.triggers || []).map((t, i) => (
              <li key={i} className="border-b border-[var(--border-default)] pb-3 text-sm last:border-0">
                <span className="text-xs uppercase text-[var(--text-muted)]">{t.weight}</span>
                <p className="font-medium">{t.title}</p>
                <p className="text-xs text-[var(--text-secondary)]">
                  {t.type} {t.source ? `· ${t.source}` : ""} {t.date ? `· ${t.date}` : ""}
                </p>
              </li>
            ))}
          </ul>
        </section>

        <section className="card space-y-4 p-5">
          <h3 className="text-sm font-medium text-[var(--accent)]">Angle and rationale</h3>
          {data.recommended_angle ? (
            <p className="text-sm leading-relaxed text-[var(--text-primary)]">{data.recommended_angle}</p>
          ) : null}
          <p className="text-sm text-[var(--text-secondary)]">{data.contact_score_reason}</p>
        </section>

        <section className="card p-5">
          <h3 className="text-sm font-medium text-[var(--accent)]">Key people</h3>
          <ul className="mt-3 space-y-2 text-sm">
            {(data.key_people || []).slice(0, 8).map((p, i) => (
              <li key={i}>
                <span className="font-medium">{p.name}</span>
                {p.title ? <span className="text-[var(--text-secondary)]"> — {p.title}</span> : null}
                {p.linkedin ? (
                  <a className="ml-2 text-xs text-[var(--accent)] hover:underline" href={p.linkedin} target="_blank" rel="noreferrer">
                    LinkedIn
                  </a>
                ) : null}
              </li>
            ))}
            {(data.key_people || []).length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No data—refresh the analysis.</p>
            ) : null}
          </ul>
        </section>

        <section className="card p-5">
          <h3 className="text-sm font-medium text-[var(--accent)]">Recent news</h3>
          <ul className="mt-3 space-y-3 text-sm">
            {(data.recent_news || []).slice(0, 6).map((n, i) => (
              <li key={i} className="border-b border-[var(--border-default)] pb-2 last:border-0">
                <p className="font-medium">{n.title}</p>
                <p className="text-xs text-[var(--text-muted)]">{n.date}</p>
                {n.summary ? <p className="mt-1 text-[var(--text-secondary)]">{n.summary}</p> : null}
                {n.url ? (
                  <a href={n.url} target="_blank" rel="noreferrer" className="mt-1 inline-block text-xs text-[var(--accent)] hover:underline">
                    Source
                  </a>
                ) : null}
              </li>
            ))}
            {(data.recent_news || []).length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No news in this snapshot.</p>
            ) : null}
          </ul>
        </section>

        {data.funding_info && Object.keys(data.funding_info).length > 0 ? (
          <section className="card p-5 lg:col-span-2">
            <h3 className="text-sm font-medium text-[var(--accent)]">Funding</h3>
            <FundingDetails info={data.funding_info} />
          </section>
        ) : null}

        {(data.social_mentions || []).length > 0 ? (
          <section className="card p-5 lg:col-span-2">
            <h3 className="text-sm font-medium text-[var(--accent)]">Social mentions</h3>
            <ul className="mt-2 space-y-2 text-sm text-[var(--text-secondary)]">
              {(data.social_mentions || []).slice(0, 10).map((s, i) => (
                <li key={i}>
                  <span className="text-[var(--text-muted)]">{s.platform}</span>
                  {s.author ? <span className="text-[var(--text-muted)]"> · {s.author}</span> : null}
                  {s.date ? <span className="text-[var(--text-muted)]"> · {s.date}</span> : null} — {s.text}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>

      <p className="mt-8 hidden text-center text-xs text-[var(--text-muted)] print:block">
        Generated from APEX Intelligence — {data.generated_at}
      </p>
    </PageShell>
  );
}

function FundingDetails({ info }: { info: Record<string, unknown> }) {
  const stage = info.stage != null ? String(info.stage) : null;
  const amount = info.amount != null ? String(info.amount) : null;
  const date = info.date != null ? String(info.date) : null;
  const investors = info.investors;
  const invStr =
    Array.isArray(investors) ? (investors as unknown[]).map((x) => String(x)).join(", ") : investors != null ? String(investors) : null;
  if (!stage && !amount && !date && !invStr) {
    return <pre className="mt-2 overflow-auto text-xs text-[var(--text-secondary)]">{JSON.stringify(info, null, 2)}</pre>;
  }
  return (
    <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
      {stage ? (
        <>
          <dt className="text-[var(--text-muted)]">Stage</dt>
          <dd>{stage}</dd>
        </>
      ) : null}
      {amount ? (
        <>
          <dt className="text-[var(--text-muted)]">Amount</dt>
          <dd>{amount}</dd>
        </>
      ) : null}
      {date ? (
        <>
          <dt className="text-[var(--text-muted)]">Date</dt>
          <dd>{date}</dd>
        </>
      ) : null}
      {invStr ? (
        <>
          <dt className="text-[var(--text-muted)]">Investors</dt>
          <dd className="sm:col-span-1">{invStr}</dd>
        </>
      ) : null}
    </dl>
  );
}
