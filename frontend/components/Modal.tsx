"use client";

import { useEffect, useRef, type ReactNode } from "react";

interface Props {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  wide?: boolean;
}

export function Modal({ open, onClose, title, children, wide }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    else if (!open && el.open) el.close();
  }, [open]);

  if (!open) return null;

  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      className={`fixed inset-0 z-50 m-auto rounded-xl border border-[var(--border-default)] bg-[var(--bg-surface)] p-0 shadow-2xl backdrop:bg-black/50 ${
        wide ? "w-[min(90vw,900px)]" : "w-[min(90vw,560px)]"
      }`}
    >
      <div className="flex items-center justify-between border-b border-[var(--border-default)] px-6 py-4">
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h2>
        <button
          type="button"
          onClick={onClose}
          className="text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)]"
        >
          &times;
        </button>
      </div>
      <div className="max-h-[70vh] overflow-y-auto px-6 py-5">{children}</div>
    </dialog>
  );
}
