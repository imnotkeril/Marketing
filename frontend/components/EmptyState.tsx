type Props = {
  title: string;
  hint: string;
};

export function EmptyState({ title, hint }: Props) {
  return (
    <div className="rounded-xl border border-dashed border-[var(--border-default)] bg-[var(--bg-surface)]/50 px-4 py-8 text-center">
      <p className="text-sm font-medium text-[var(--text-primary)]">{title}</p>
      <p className="mx-auto mt-2 max-w-md text-xs text-[var(--text-secondary)]">{hint}</p>
    </div>
  );
}
