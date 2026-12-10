import Link from "next/link";

import { ThemeToggle } from "@/components/layout/theme-toggle";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="flex h-14 items-center justify-between border-b border-border px-4">
        <Link href="/login" className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-sm font-bold text-primary-foreground">
            N
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold">NEXUS AI</p>
            <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
              Enterprise knowledge intelligence
            </p>
          </div>
        </Link>
        <ThemeToggle />
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-md">{children}</div>
      </main>

      <footer className="px-4 pb-6 text-center text-[11px] text-muted-foreground">
        Local-first deployment · documents never leave your infrastructure by default
      </footer>
    </div>
  );
}
