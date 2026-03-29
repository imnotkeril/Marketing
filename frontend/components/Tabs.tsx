"use client";

export type Tab = { id: string; label: string };

interface Props {
  tabs: Tab[];
  active: string;
  onChange: (id: string) => void;
}

export function Tabs({ tabs, active, onChange }: Props) {
  return (
    <nav className="flex gap-1 overflow-x-auto border-b border-[var(--border-default)] pb-px">
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          onClick={() => onChange(t.id)}
          className={`whitespace-nowrap rounded-t-lg px-4 py-2 text-sm font-medium transition-colors ${
            active === t.id
              ? "border-b-2 border-[var(--accent)] text-[var(--accent)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          {t.label}
        </button>
      ))}
    </nav>
  );
}
