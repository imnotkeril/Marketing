"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Dashboard" },
  { href: "/intelligence", label: "Intelligence" },
  { href: "/prospecting", label: "Prospecting" },
  { href: "/outreach", label: "Outreach" },
  { href: "/pipeline", label: "Pipeline" },
  { href: "/content", label: "Content" },
  { href: "/autopilot", label: "Auto-Pilot" },
];

export function Nav() {
  const path = usePathname();
  return (
    <nav className="flex flex-wrap gap-2 border-b border-[var(--border-default)] px-6 py-4">
      {links.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className={`rounded-md px-3 py-1.5 text-sm ${
            path === l.href
              ? "bg-[var(--accent)]/15 text-[var(--accent)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
