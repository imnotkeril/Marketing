import Link from "next/link";
import { serverApiGet } from "@/lib/server-api";

type Health = { status: string; ts: string };
type Spend = { today_usd: number; alert_threshold_usd: number; alert: boolean };
type DbHealth = { status: string; database?: string; detail?: string };

async function load() {
  try {
    const [health, spend] = await Promise.all([
      serverApiGet<Health>("/api/health"),
      serverApiGet<Spend>("/api/health/ai-spend"),
    ]);
    let db: DbHealth | null = null;
    try {
      db = await serverApiGet<DbHealth>("/api/health/db");
    } catch (e) {
      db = { status: "error", database: "check failed", detail: String(e) };
    }
    return { health, spend, db, err: null as string | null };
  } catch (e) {
    return { health: null, spend: null, db: null, err: String(e) };
  }
}

const modules = [
  {
    href: "/intelligence",
    title: "Intelligence",
    desc: "M1 — company analysis, triggers, Contact Score",
  },
  {
    href: "/prospecting",
    title: "Prospecting",
    desc: "M2 — ICP, company search, prioritization",
  },
  { href: "/outreach", title: "Outreach", desc: "M3 — personalized pitches" },
  { href: "/pipeline", title: "Pipeline", desc: "M5 — deals and forecast" },
  { href: "/content", title: "Content", desc: "M4 — RSS and drafts" },
  { href: "/autopilot", title: "Auto-Pilot", desc: "M6 — orchestrator" },
];

export default async function DashboardPage() {
  const { health, spend, db, err } = await load();

  return (
    <div className="space-y-10">
      <div>
        <h2 className="font-display text-3xl tracking-tight text-[var(--text-primary)]">Command center</h2>
        <p className="mt-2 max-w-2xl text-sm text-[var(--text-secondary)]">
          System overview and quick links to modules. Postgres must be running and <code className="font-mono">alembic upgrade head</code> applied
          (Docker Compose does this on backend start). Use the footer panel for API keys without editing <code className="font-mono">.env</code> on the
          frontend.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <section className="card p-6">
          <h3 className="text-sm font-medium uppercase tracking-wide text-[var(--accent)]">API</h3>
          {err ? (
            <p className="mt-3 text-sm text-[var(--danger)]">{err}</p>
          ) : (
            <ul className="mt-4 space-y-2 font-mono text-sm text-[var(--text-secondary)]">
              <li>status: {health?.status}</li>
              <li className="break-all">ts: {health?.ts}</li>
              <li className={db?.status === "ok" ? "" : "text-[var(--danger)]"}>
                database: {db?.database ?? "unknown"} {db?.detail ? `— ${db.detail}` : ""}
              </li>
            </ul>
          )}
        </section>
        <section className="card p-6">
          <h3 className="text-sm font-medium uppercase tracking-wide text-[var(--accent)]">AI spend (today)</h3>
          {spend && (
            <div className="mt-4 space-y-2">
              <p className="font-mono text-4xl text-[var(--accent)]">${spend.today_usd.toFixed(4)}</p>
              <p className="text-sm text-[var(--text-secondary)]">
                Threshold ${spend.alert_threshold_usd} — {spend.alert ? "exceeded" : "within limit"}
              </p>
            </div>
          )}
        </section>
      </div>

      <section>
        <h3 className="mb-4 text-sm font-medium uppercase tracking-wide text-[var(--text-secondary)]">Modules</h3>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {modules.map((m) => (
            <Link
              key={m.href}
              href={m.href}
              className="card group block p-5 transition hover:border-[var(--accent)]/40 hover:shadow-[0_0_24px_var(--accent-glow)]"
            >
              <p className="font-display text-lg text-[var(--text-primary)] group-hover:text-[var(--accent)]">{m.title}</p>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">{m.desc}</p>
              <p className="mt-3 font-mono text-xs text-[var(--text-muted)]">{m.href}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
