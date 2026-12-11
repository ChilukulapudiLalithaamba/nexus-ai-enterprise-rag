"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";

export function DropdownMenu({
  trigger,
  children,
  align = "right",
  className,
}: {
  trigger: React.ReactNode;
  children: React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative">
      <div onClick={() => setOpen((value) => !value)}>{trigger}</div>
      {open ? (
        <>
          <button
            type="button"
            aria-label="Close menu"
            className="fixed inset-0 z-30 cursor-default bg-transparent"
            onClick={() => setOpen(false)}
          />
          <div
            className={cn(
              "absolute z-40 mt-2 min-w-44 rounded-md border border-border bg-card p-1 shadow-lg",
              align === "right" ? "right-0" : "left-0",
              className,
            )}
          >
            <div onClick={() => setOpen(false)}>{children}</div>
          </div>
        </>
      ) : null}
    </div>
  );
}

export function DropdownItem({
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={cn(
        "flex w-full items-center rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted",
        className,
      )}
      {...props}
    />
  );
}
