"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { Modal } from "@/components/Modal";
import { PageShell } from "@/components/PageShell";
import { Tabs } from "@/components/Tabs";
import { apiGet, apiPost } from "@/lib/api";

type CompanyRow = {
  id: string;
  name: string;
  domain?: string | null;
  contact_score?: number;
  industry?: string | null;
};

type GenResult = {
  subject?: string | null;
  body?: string;
  platform?: string;
  message_type?: string;
  generation_context?: { triggers_used?: { title?: string }[] };
};

type SeqRow = {
  id: string;
  name: string;
  company_id?: string | null;
  company_name?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  status?: string;
  current_step?: number;
};

type SeqMessage = {
  id: string;
  step: number;
  platform: string;
  subject?: string | null;
  body: string;
  status: string;
  scheduled_at?: string | null;
  sent_at?: string | null;
};

type PendingRow = {
  id: string;
  sequence_id: string;
  step_number: number;
  platform: string;
  status: string;
  subject?: string | null;
  scheduled_at?: string | null;
  sequence_name?: string | null;
};

type StatsData = {
  messages_total: number;
  sent: number;
  replied: number;
  bounced?: number;
  reply_rate: number | null;
  bounce_rate?: number | null;
  by_step: { step: number; messages: number; sent: number; replied: number; reply_rate: number | null }[];
  ab_variants: Record<string, number>;
};

function SequencesPanel({ sequences, loading }: { sequences: SeqRow[]; loading: boolean }) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<SeqMessage[]>([]);
  const [loadingMsgs, setLoadingMsgs] = useState(false);

  async function toggleExpand(id: string) {
    if (expandedId === id) {
      setExpandedId(null);
      return;
    }
    setExpandedId(id);
    setLoadingMsgs(true);
    try {
      const data = await apiGet<{ messages: SeqMessage[] }>(`/api/outreach/sequences/${id}`);
      setMessages(data.messages || []);
    } catch {
      setMessages([]);
    } finally {
      setLoadingMsgs(false);
    }
  }

  async function markSent(msgId: string) {
    try {
      await apiPost(`/api/outreach/messages/${msgId}/send`, {});
      if (expandedId) await toggleExpand(expandedId);
    } catch {
      /* ignore */
    }
  }

  return (
    <section className="card p-6">
      {loading ? <LoadingSpinner label="Loading sequences…" /> : null}
      {!loading && sequences.length === 0 ? (
        <EmptyState title="No sequences" hint="Save a generated pitch to create one." />
      ) : (
        <ul className="space-y-3">
          {sequences.map((s) => (
            <li key={s.id} className="rounded-lg border border-[var(--border-default)]">
              <button
                type="button"
                className="flex w-full items-start gap-3 px-4 py-3 text-left transition hover:bg-[var(--bg-elevated)]"
                onClick={() => toggleExpand(s.id)}
              >
                <span className="text-xs text-[var(--accent)]">{expandedId === s.id ? "▾" : "▸"}</span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{s.name}</p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {s.company_name || "—"} · {s.contact_name || ""} {s.contact_email ? `<${s.contact_email}>` : ""} · step {s.current_step} · {s.status}
                  </p>
                </div>
              </button>
              {expandedId === s.id && (
                <div className="border-t border-[var(--border-default)] px-4 py-3">
                  {loadingMsgs ? (
                    <LoadingSpinner label="Loading steps…" />
                  ) : messages.length === 0 ? (
                    <p className="text-sm text-[var(--text-secondary)]">No messages in this sequence yet.</p>
                  ) : (
                    <div className="space-y-3">
                      {messages.map((m) => (
                        <div key={m.id} className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)] p-3 text-sm">
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-xs text-[var(--accent)]">Step {m.step} · {m.platform}</span>
                            <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${m.status === "sent" ? "bg-emerald-500/10 text-emerald-600" : m.status === "replied" ? "bg-blue-500/10 text-blue-600" : m.status === "bounced" ? "bg-red-500/10 text-red-600" : "bg-zinc-500/10 text-zinc-500"}`}>
                              {m.status}
                            </span>
                          </div>
                          {m.subject ? <p className="mt-1 font-medium text-[var(--text-primary)]">{m.subject}</p> : null}
                          <p className="mt-1 whitespace-pre-wrap text-[var(--text-secondary)]">{m.body.slice(0, 400)}{m.body.length > 400 ? "…" : ""}</p>
                          {m.scheduled_at ? <p className="mt-1 font-mono text-[10px] text-[var(--text-muted)]">Scheduled: {m.scheduled_at}</p> : null}
                          {m.status === "draft" && (
                            <button type="button" className="btn-primary mt-2 py-1 text-xs" onClick={() => markSent(m.id)}>
                              Mark sent
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function escapeRegExp(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function HighlightedBody({ body, triggers }: { body: string; triggers: { title?: string }[] }) {
  const titles = useMemo(() => {
    const t = Array.from(new Set(triggers.map((x) => x.title).filter(Boolean))) as string[];
    return t.sort((a, b) => b.length - a.length);
  }, [triggers]);

  const nodes = useMemo(() => {
    if (!titles.length || !body) return [<span key="0">{body}</span>];
    try {
      const pattern = new RegExp(`(${titles.map(escapeRegExp).join("|")})`, "gi");
      const parts = body.split(pattern);
      return parts.map((part, i) => {
        const isHit = titles.some((t) => t.toLowerCase() === part.toLowerCase());
        if (isHit) {
          return (
            <mark key={i} className="rounded bg-[var(--accent)]/25 px-0.5 text-[var(--text-primary)]">
              {part}
            </mark>
          );
        }
        return <span key={i}>{part}</span>;
      });
    } catch {
      return [<span key="0">{body}</span>];
    }
  }, [body, titles]);

  return <div className="whitespace-pre-wrap text-sm leading-relaxed">{nodes}</div>;
}

function OutreachContent() {
  const searchParams = useSearchParams();
  const [tab, setTab] = useState("generate");

  const [companies, setCompanies] = useState<CompanyRow[]>([]);
  const [companyId, setCompanyId] = useState("");
  const [bulkIds, setBulkIds] = useState<string[]>([]);

  const [contactName, setContactName] = useState("");
  const [contactRole, setContactRole] = useState("");
  const [contactPost, setContactPost] = useState("");

  const [platform, setPlatform] = useState("email");
  const [messageType, setMessageType] = useState("cold_email");
  const [tone, setTone] = useState("professional");
  const [language, setLanguage] = useState("en");
  const [product, setProduct] = useState("");
  const [ctaType, setCtaType] = useState("book a 15-min call");
  const [prevMessage, setPrevMessage] = useState("");
  const [followupAngle, setFollowupAngle] = useState("");

  const [loadingList, setLoadingList] = useState(true);
  const [loadingGen, setLoadingGen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [lastResult, setLastResult] = useState<GenResult | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");

  const [sequences, setSequences] = useState<SeqRow[]>([]);
  const [saveOpen, setSaveOpen] = useState(false);
  const [newSeqName, setNewSeqName] = useState("My sequence");
  const [pickSeqId, setPickSeqId] = useState("");
  const [saving, setSaving] = useState(false);

  const [pending, setPending] = useState<PendingRow[]>([]);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [loadingAux, setLoadingAux] = useState(false);

  const loadCompanies = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      const r = await apiGet<{ items: CompanyRow[] }>("/api/intelligence/companies/recent");
      setCompanies(r.items || []);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoadingList(false);
    }
  }, []);

  const loadSequences = useCallback(async () => {
    const r = await apiGet<{ items: SeqRow[] }>("/api/outreach/sequences");
    setSequences(r.items || []);
    setPickSeqId((prev) => prev || r.items?.[0]?.id || "");
  }, []);

  const loadPending = useCallback(async () => {
    const r = await apiGet<{ items: PendingRow[] }>("/api/outreach/pending");
    setPending(r.items || []);
  }, []);

  const loadStats = useCallback(async () => {
    const r = await apiGet<StatsData>("/api/outreach/stats");
    setStats(r);
  }, []);

  useEffect(() => {
    loadCompanies();
  }, [loadCompanies]);

  useEffect(() => {
    const q = searchParams.get("companyId");
    const multi = searchParams.get("companyIds");
    if (multi) {
      const ids = multi.split(",").map((s) => s.trim()).filter(Boolean);
      setBulkIds(ids);
      if (ids.length) setCompanyId(ids[0]);
    } else {
      setBulkIds([]);
      if (q) setCompanyId(q);
    }
  }, [searchParams]);

  useEffect(() => {
    if (tab === "sequences" || tab === "pending" || tab === "stats") {
      setLoadingAux(true);
      setError(null);
      (async () => {
        try {
          if (tab === "sequences") await loadSequences();
          if (tab === "pending") await loadPending();
          if (tab === "stats") await loadStats();
        } catch (e) {
          setError(String(e));
        } finally {
          setLoadingAux(false);
        }
      })();
    }
  }, [tab, loadSequences, loadPending, loadStats]);

  async function generate() {
    if (!companyId) {
      setError("Pick a company from the list or paste a UUID.");
      return;
    }
    setLoadingGen(true);
    setError(null);
    setLastResult(null);
    try {
      const contact =
        contactName || contactRole || contactPost
          ? { name: contactName || undefined, role: contactRole || undefined, recent_post: contactPost || undefined }
          : undefined;
      const r = await apiPost<GenResult>("/api/outreach/generate", {
        company_id: companyId,
        contact,
        platform,
        message_type: messageType,
        tone,
        language,
        product_description: product || undefined,
        cta_type: ctaType,
        previous_message_body: prevMessage || undefined,
        followup_angle: followupAngle || undefined,
      });
      setLastResult(r);
      setEditSubject(r.subject || "");
      setEditBody(r.body || "");
    } catch (e) {
      setError(String(e));
    } finally {
      setLoadingGen(false);
    }
  }

  async function batchGenerate() {
    if (bulkIds.length < 2) {
      setError("Bulk needs multiple company IDs (e.g. from Prospecting).");
      return;
    }
    setLoadingGen(true);
    setError(null);
    try {
      type BatchItem = GenResult & { company_id?: string; ok?: boolean; error?: string };
      const r = await apiPost<{ items: BatchItem[] }>("/api/outreach/batch", {
        company_ids: bulkIds.slice(0, 10),
        platform,
        message_type: messageType,
        tone,
        language,
        product_description: product || undefined,
        cta_type: ctaType,
        contact:
          contactName || contactRole || contactPost
            ? { name: contactName || undefined, role: contactRole || undefined, recent_post: contactPost || undefined }
            : undefined,
      });
      const firstOk = r.items?.find((x) => x.ok !== false && x.body);
      if (firstOk?.body) {
        setLastResult(firstOk);
        setEditSubject(firstOk.subject || "");
        setEditBody(firstOk.body || "");
      }
      const nOk = r.items?.filter((x) => x.ok !== false).length ?? 0;
      setError(`Batch: ${nOk}/${r.items?.length ?? 0} succeeded. Preview shows first successful message.`);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoadingGen(false);
    }
  }

  function copy() {
    const t = editSubject ? `Subject: ${editSubject}\n\n${editBody}` : editBody;
    if (t) void navigator.clipboard.writeText(t);
  }

  async function saveToSequence() {
    if (!editBody.trim()) {
      setError("Nothing to save.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      let sid = pickSeqId;
      if (!sid) {
        const cr = await apiPost<{ id: string }>("/api/outreach/sequence/create", {
          name: newSeqName,
          company_id: companyId || undefined,
          contact:
            contactName || contactRole
              ? { name: contactName || undefined, role: contactRole || undefined }
              : undefined,
        });
        sid = cr.id;
      }
      await apiPost(`/api/outreach/sequences/${sid}/messages`, {
        platform,
        subject: editSubject || null,
        body: editBody,
        generation_context: lastResult?.generation_context || undefined,
      });
      setSaveOpen(false);
      await loadSequences();
      setTab("sequences");
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  const charLimit = platform === "linkedin_connection" || messageType === "linkedin_connection" ? 300 : null;
  const triggersUsed = lastResult?.generation_context?.triggers_used || [];

  return (
    <PageShell
      title="Outreach"
      description="§2 M1-powered pitches: triggers, angle, platform limits. Tabs: generate, sequences, pending actions, stats."
      actions={
        <Link href="/intelligence" className="btn-secondary">
          Intelligence
        </Link>
      }
    >
      <Tabs
        tabs={[
          { id: "generate", label: "Generate pitch" },
          { id: "sequences", label: "Sequences" },
          { id: "pending", label: "Pending" },
          { id: "stats", label: "Stats" },
        ]}
        active={tab}
        onChange={setTab}
      />

      <div className="mt-6">
        {error && (
          <div className="mb-4 rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-3 py-2 text-sm text-[var(--danger)]">
            {error}
          </div>
        )}

        {tab === "generate" && (
          <div className="grid gap-8 xl:grid-cols-5">
            <section className="card p-0 overflow-hidden xl:col-span-2">
              <div className="border-b border-[var(--border-default)] px-4 py-3">
                <h3 className="text-sm font-medium text-[var(--accent)]">Company</h3>
              </div>
              {loadingList ? (
                <div className="p-6">
                  <LoadingSpinner />
                </div>
              ) : companies.length === 0 ? (
                <div className="p-4">
                  <EmptyState title="No companies" hint="Run Intelligence or Prospecting search first." />
                </div>
              ) : (
                <div className="max-h-[320px] overflow-y-auto">
                  <ul className="divide-y divide-[var(--border-default)]">
                    {companies.map((c) => (
                      <li key={c.id}>
                        <button
                          type="button"
                          className={`flex w-full items-start gap-3 px-4 py-3 text-left text-sm transition hover:bg-[var(--bg-elevated)] ${
                            companyId === c.id ? "bg-[var(--accent)]/10" : ""
                          }`}
                          onClick={() => setCompanyId(c.id)}
                        >
                          <div className="min-w-0 flex-1">
                            <p className="truncate font-medium">{c.name}</p>
                            <p className="font-mono text-xs text-[var(--text-muted)]">{c.domain}</p>
                          </div>
                          <span className="font-mono text-xs text-[var(--accent)]">{c.contact_score}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {bulkIds.length > 1 ? (
                <div className="border-b border-[var(--border-default)] px-3 py-2">
                  <p className="text-xs text-[var(--text-muted)]">Prospecting bulk ({bulkIds.length})</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {bulkIds.map((id) => (
                      <button
                        key={id}
                        type="button"
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                          companyId === id ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--accent)]" : "border-[var(--border-default)]"
                        }`}
                        onClick={() => setCompanyId(id)}
                      >
                        {id.slice(0, 8)}…
                      </button>
                    ))}
                  </div>
                  <button type="button" className="btn-secondary mt-2 w-full text-xs" disabled={loadingGen} onClick={batchGenerate}>
                    Bulk generate (max 10)
                  </button>
                </div>
              ) : null}
              <div className="border-t border-[var(--border-default)] p-3">
                <p className="text-xs text-[var(--text-muted)]">Company UUID</p>
                <input
                  className="input mt-1 w-full px-2 py-1.5 font-mono text-xs"
                  value={companyId}
                  onChange={(e) => setCompanyId(e.target.value)}
                />
              </div>
            </section>

            <section className="card space-y-4 p-6 xl:col-span-3">
              <h3 className="text-sm font-medium text-[var(--accent)]">Inputs (§2.1)</h3>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-xs text-[var(--text-secondary)]">
                  Contact name
                  <input className="input mt-1 w-full px-3 py-2 text-sm" value={contactName} onChange={(e) => setContactName(e.target.value)} />
                </label>
                <label className="text-xs text-[var(--text-secondary)]">
                  Role
                  <input className="input mt-1 w-full px-3 py-2 text-sm" value={contactRole} onChange={(e) => setContactRole(e.target.value)} />
                </label>
              </div>
              <label className="block text-xs text-[var(--text-secondary)]">
                Recent post / note (optional)
                <textarea
                  className="input mt-1 min-h-[56px] w-full px-3 py-2 text-sm"
                  value={contactPost}
                  onChange={(e) => setContactPost(e.target.value)}
                  placeholder="Grok/LinkedIn style hook…"
                />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="text-xs text-[var(--text-secondary)]">
                  Platform
                  <select className="input mt-1 w-full px-3 py-2 text-sm" value={platform} onChange={(e) => setPlatform(e.target.value)}>
                    <option value="email">Email</option>
                    <option value="linkedin_connection">LinkedIn connection</option>
                    <option value="linkedin_inmail">LinkedIn InMail</option>
                  </select>
                </label>
                <label className="text-xs text-[var(--text-secondary)]">
                  Message type (§2.2)
                  <select className="input mt-1 w-full px-3 py-2 text-sm" value={messageType} onChange={(e) => setMessageType(e.target.value)}>
                    <option value="cold_email">Cold email</option>
                    <option value="linkedin_inmail">LinkedIn InMail</option>
                    <option value="linkedin_connection">LinkedIn connection</option>
                    <option value="follow_up_1">Follow-up #1</option>
                    <option value="follow_up_2">Follow-up #2 (breakup)</option>
                    <option value="meeting_request">Meeting request</option>
                  </select>
                </label>
                <label className="text-xs text-[var(--text-secondary)]">
                  Tone
                  <select className="input mt-1 w-full px-3 py-2 text-sm" value={tone} onChange={(e) => setTone(e.target.value)}>
                    <option value="professional">Professional</option>
                    <option value="casual">Casual</option>
                  </select>
                </label>
                <label className="text-xs text-[var(--text-secondary)]">
                  Language
                  <input className="input mt-1 w-full px-3 py-2 text-sm" value={language} onChange={(e) => setLanguage(e.target.value)} placeholder="en" />
                </label>
              </div>
              <label className="block text-xs text-[var(--text-secondary)]">
                Product / service
                <textarea
                  className="input mt-1 min-h-[72px] w-full px-3 py-2 text-sm"
                  value={product}
                  onChange={(e) => setProduct(e.target.value)}
                />
              </label>
              <label className="block text-xs text-[var(--text-secondary)]">
                CTA
                <input className="input mt-1 w-full px-3 py-2 text-sm" value={ctaType} onChange={(e) => setCtaType(e.target.value)} />
              </label>
              <details className="rounded-lg border border-[var(--border-default)] px-3 py-2 text-xs">
                <summary className="cursor-pointer text-[var(--accent)]">Follow-up context (§3.2)</summary>
                <label className="mt-2 block text-[var(--text-secondary)]">
                  Previous message (paste)
                  <textarea
                    className="input mt-1 min-h-[80px] w-full px-2 py-1.5 text-sm"
                    value={prevMessage}
                    onChange={(e) => setPrevMessage(e.target.value)}
                  />
                </label>
                <label className="mt-2 block text-[var(--text-secondary)]">
                  New angle hint
                  <input className="input mt-1 w-full px-2 py-1.5 text-sm" value={followupAngle} onChange={(e) => setFollowupAngle(e.target.value)} placeholder="social_proof" />
                </label>
              </details>

              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-primary" disabled={loadingGen} onClick={generate}>
                  {loadingGen ? "Generating…" : "Generate"}
                </button>
                <button type="button" className="btn-secondary" disabled={loadingGen || !lastResult} onClick={generate}>
                  Regenerate
                </button>
                <button type="button" className="btn-secondary" onClick={copy} disabled={!editBody}>
                  Copy
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    void loadSequences();
                    setSaveOpen(true);
                  }}
                  disabled={!editBody.trim()}
                >
                  Save to sequence
                </button>
              </div>

              {editSubject !== undefined && (platform === "email" || messageType.includes("email")) ? (
                <label className="block text-xs text-[var(--text-secondary)]">
                  Subject (edit)
                  <input className="input mt-1 w-full px-3 py-2 text-sm" value={editSubject} onChange={(e) => setEditSubject(e.target.value)} />
                </label>
              ) : null}

              <div>
                <div className="flex items-center justify-between">
                  <p className="text-xs uppercase text-[var(--text-muted)]">Message (edit)</p>
                  {charLimit !== null ? (
                    <span className={`font-mono text-xs ${editBody.length > charLimit ? "text-[var(--danger)]" : "text-[var(--text-muted)]"}`}>
                      {editBody.length}/{charLimit} chars
                    </span>
                  ) : (
                    <span className="font-mono text-xs text-[var(--text-muted)]">{editBody.split(/\s+/).filter(Boolean).length} words</span>
                  )}
                </div>
                <textarea
                  className="input mt-1 min-h-[220px] w-full px-3 py-2 font-sans text-sm leading-relaxed"
                  value={editBody}
                  onChange={(e) => setEditBody(e.target.value)}
                />
              </div>

              {lastResult ? (
                <div className="rounded-lg border border-[var(--border-default)] bg-[var(--bg-elevated)]/50 p-4">
                  <p className="text-xs font-medium text-[var(--accent)]">Preview with trigger highlights (§6)</p>
                  <div className="mt-2">
                    <HighlightedBody body={editBody} triggers={triggersUsed} />
                  </div>
                </div>
              ) : (
                <p className="text-sm text-[var(--text-secondary)]">Output appears after Generate.</p>
              )}
            </section>
          </div>
        )}

        {tab === "sequences" && (
          <SequencesPanel sequences={sequences} loading={loadingAux} />
        )}

        {tab === "pending" && (
          <section className="card p-6">
            <button type="button" className="btn-secondary mb-4 text-sm" onClick={() => loadPending()}>
              Refresh
            </button>
            {loadingAux ? <LoadingSpinner /> : null}
            {!loadingAux && pending.length === 0 ? (
              <EmptyState title="Nothing pending today" hint="Draft messages or items scheduled for today (UTC)." />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Sequence</th>
                      <th>Step</th>
                      <th>Platform</th>
                      <th>Status</th>
                      <th>Scheduled</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pending.map((p) => (
                      <tr key={p.id}>
                        <td>{p.sequence_name || p.sequence_id.slice(0, 8)}</td>
                        <td>{p.step_number}</td>
                        <td>{p.platform}</td>
                        <td>{p.status}</td>
                        <td className="font-mono text-xs">{p.scheduled_at || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === "stats" && (
          <section className="card space-y-4 p-6">
            {loadingAux ? <LoadingSpinner label="Loading stats…" /> : null}
            {stats && !loadingAux ? (
              <>
                <div className="grid gap-4 sm:grid-cols-4">
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Total messages</p>
                    <p className="font-mono text-2xl text-[var(--accent)]">{stats.messages_total}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Sent</p>
                    <p className="font-mono text-2xl">{stats.sent}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Replied</p>
                    <p className="font-mono text-2xl">{stats.replied}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Reply rate</p>
                    <p className="font-mono text-2xl">{stats.reply_rate != null ? `${(stats.reply_rate * 100).toFixed(1)}%` : "—"}</p>
                  </div>
                  <div className="rounded-lg border border-[var(--border-default)] p-4">
                    <p className="text-xs text-[var(--text-muted)]">Bounced</p>
                    <p className="font-mono text-2xl">{stats.bounced ?? 0}</p>
                    {stats.bounce_rate != null ? (
                      <p className="mt-1 text-xs text-[var(--text-muted)]">{(stats.bounce_rate * 100).toFixed(1)}% rate</p>
                    ) : null}
                  </div>
                </div>
                <h4 className="text-sm font-medium text-[var(--accent)]">By step</h4>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Step</th>
                        <th>Messages</th>
                        <th>Sent</th>
                        <th>Replied</th>
                        <th>Reply rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stats.by_step.map((row) => (
                        <tr key={row.step}>
                          <td>{row.step}</td>
                          <td>{row.messages}</td>
                          <td>{row.sent}</td>
                          <td>{row.replied}</td>
                          <td>{row.reply_rate != null ? `${(row.reply_rate * 100).toFixed(1)}%` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {Object.keys(stats.ab_variants).length > 0 ? (
                  <p className="text-xs text-[var(--text-secondary)]">A/B variants: {JSON.stringify(stats.ab_variants)}</p>
                ) : null}
              </>
            ) : null}
          </section>
        )}
      </div>

      <Modal open={saveOpen} onClose={() => setSaveOpen(false)} title="Save to sequence">
        <div className="space-y-4">
          <label className="block text-xs text-[var(--text-secondary)]">
            New sequence name (creates if none selected)
            <input className="input mt-1 w-full px-3 py-2 text-sm" value={newSeqName} onChange={(e) => setNewSeqName(e.target.value)} />
          </label>
          <label className="block text-xs text-[var(--text-secondary)]">
            Or append to existing
            <select className="input mt-1 w-full px-3 py-2 text-sm" value={pickSeqId} onChange={(e) => setPickSeqId(e.target.value)}>
              <option value="">— Create new —</option>
              {sequences.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="btn-primary" disabled={saving} onClick={saveToSequence}>
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </Modal>
    </PageShell>
  );
}

export default function OutreachPage() {
  return (
    <Suspense
      fallback={
        <div className="p-10">
          <LoadingSpinner label="Loading outreach…" />
        </div>
      }
    >
      <OutreachContent />
    </Suspense>
  );
}
