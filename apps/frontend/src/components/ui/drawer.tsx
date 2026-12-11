"use client";

import { useEffect } from "react";

import { cn } from "@/lib/utils";

export function Drawer({
  open,
  title,
  children,
  onClose,
  side = "right",
  className,
}: {
  open: boolean;
  title: string;
  children?: React.ReactNode;
  onClose: () => void;
  side?: "left" | "right";
  className?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex" onClick={onClose}>
      <div className={cn("absolute inset-0 bg-black/30", side === "left" ? "" : "")} />
      <div
        className={cn(
          "relative flex h-full w-80 max-w-[90vw] flex-col border-border bg-card shadow-xl",
          side === "left" ? "border-r" : "ml-auto border-l",
          className,
        )}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Close drawer"
          >
            ×
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-4">{children}</div>
      </div>
    </div>
  );
}
