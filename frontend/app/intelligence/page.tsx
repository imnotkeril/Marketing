"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { PageShell } from "@/components/PageShell";
import { apiPost } from "@/lib/api";

type AnalyzeResult = {
  company: { id: string; name: string; domain?: string | null };
  contact_score: number;
  contact_score_reason?: string | null;
  recommended_angle?: string | null;
  triggers?: { title?: string; weight?: string }[];
  cached?: boolean;
};

const SOURCE_STEPS = [
  { id: "perplexity", label: "Perplexity (research)" },
  { id: "grok", label: "Grok (social)" },
  { id: "claude", label: "Claude (analysis)" },
] as const;

export default function IntelligencePage() {
  const [company, setCompany] = useState("Stripe");
  const [domain, setDomain] = useState("stripe.com");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResult | null>(null);
  const [stepDone, setStepDone] = useState(0);

  useEffect(() => {
    if (!loading) {
      setStepDone(0);
      return;
    }
    const a = window.setTimeout(() => setStepDone(1), 450);
    const b = window.setTimeout(() => setStepDone(2), 900);
    return () => {
      window.clearTimeout(a);
      window.clearTimeout(b);
    };
  }, [loading]);

  async function run() {
    setError(null);
    setLoading(true);
    setResult(null);
    setStepDone(0);
    try {
      const r = await apiPost<AnalyzeResult>("/api/intelligence/analyze", {
        company: company.trim(),
        domain: domain.trim() || null,
      });
      setStepDone(SOURCE_STEPS.length);
      setResult(r);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <PageShell
      title="Company intelligence"
      description="Runs M1: web research, triggers, and Contact Score. Results are saved to the database—then open the company card, generate a pitch (Outreach), or create a deal (Pipeline)."
      actions={
        <button type="button" className="btn-primary" disabled={loading} onClick={run}>
          {loading ? "Analyzing…" : "Run analysis"}
        </button>
      }
    >
      <div className="grid gap-8 lg:grid-cols-2">
        <section className="card space-y-4 p-6">
          <h3 className="text-sm font-medium text-[var(--accent)]">Input</h3>
          <label className="block text-xs text-[var(--text-secondary)]">
            Company name
            <input
              className="input mt-1 block w-full px-3 py-2 text-sm"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
            />
          </label>
          <label className="block text-xs text-[var(--text-secondary)]">
            Domain (optional)
            <input
              className="input mt-1 block w-full px-3 py-2 font-mono text-sm"
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
              placeholder="example.com"
            />
          </label>
          {loading && (
            <div className="space-y-4">
              <LoadingSpinner label="Calling AI and saving…" />
              <ul className="space-y-2 text-xs text-[var(--text-secondary)]">
                {SOURCE_STEPS.map((s, i) => (
                  <li key={s.id} className="flex items-center gap-2">
                    <span className="font-mono text-[var(--accent)]">
                      {stepDone > i ? "✓" : stepDone === i ? "…" : "○"}
                    </span>
                    <span>{s.label}</span>
                  </li>
                ))}
              </ul>
              <p className="text-[10px] text-[var(--text-muted)]">Research → social → analysis (single request; steps mark pipeline stages).</p>
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-3 py-2 text-sm text-[var(--danger)]">
              {error}
            </div>
          )}
        </section>

        <section className="card p-6">
          <h3 className="text-sm font-medium text-[var(--accent)]">Result</h3>
          {!result && !loading && (
            <p className="mt-4 text-sm text-[var(--text-secondary)]">
              After analysis, the score, triggers, and a link to the full company card will appear here.
            </p>
          )}
          {result && (
            <div className="mt-4 space-y-4">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <p className="text-lg font-medium">{result.company.name}</p>
                  <p className="font-mono text-xs text-[var(--text-secondary)]">{result.company.domain}</p>
                </div>
                <div className="text-right">
                  <p className="text-xs uppercase text-[var(--text-secondary)]">Contact score</p>
                  <p className="font-mono text-4xl text-[var(--accent)]">{result.contact_score}</p>
                  {result.cached ? (
                    <p className="text-xs text-[var(--warning)]">From cache (24h)</p>
                  ) : null}
                </div>
              </div>
              {result.contact_score_reason ? (
                <p className="text-sm text-[var(--text-secondary)]">{result.contact_score_reason}</p>
              ) : null}
              {result.recommended_angle ? (
                <p className="text-sm text-[var(--text-primary)]">
                  <span className="text-[var(--text-muted)]">Angle: </span>
                  {result.recommended_angle}
                </p>
              ) : null}
              <div>
                <p className="text-xs uppercase text-[var(--text-secondary)]">Top triggers</p>
                <ul className="mt-2 space-y-1 text-sm">
                  {(result.triggers || []).slice(0, 5).map((t, i) => (
                    <li key={i}>
                      <span className="text-[var(--text-muted)]">{t.weight}</span> · {t.title}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link href={`/companies/${result.company.id}`} className="btn-primary inline-block text-center">
                  Open company card
                </Link>
                <Link href={`/outreach?companyId=${result.company.id}`} className="btn-secondary">
                  Generate pitch
                </Link>
                <Link href={`/pipeline?companyId=${result.company.id}`} className="btn-secondary">
                  Add to Pipeline
                </Link>
              </div>
            </div>
          )}
        </section>
      </div>
    </PageShell>
  );
}
