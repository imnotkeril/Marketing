"use client";

import { type ReactNode } from "react";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
}

interface Props<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  emptyTitle?: string;
  emptyHint?: string;
  maxHeight?: string;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  emptyTitle = "No data",
  emptyHint,
  maxHeight,
}: Props<T>) {
  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border-default)] px-6 py-10 text-center">
        <p className="text-sm font-medium text-[var(--text-secondary)]">{emptyTitle}</p>
        {emptyHint && <p className="mt-1 text-xs text-[var(--text-muted)]">{emptyHint}</p>}
      </div>
    );
  }

  return (
    <div className={`table-wrap ${maxHeight ? `max-h-[${maxHeight}] overflow-y-auto` : ""}`} style={maxHeight ? { maxHeight } : undefined}>
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={c.className}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={rowKey(r)}
              onClick={onRowClick ? () => onRowClick(r) : undefined}
              className={onRowClick ? "cursor-pointer hover:bg-[var(--accent-glow)]" : ""}
            >
              {columns.map((c) => (
                <td key={c.key} className={c.className}>
                  {c.render(r)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
