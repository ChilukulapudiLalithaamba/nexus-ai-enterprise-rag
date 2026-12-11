"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { useAuth } from "@/components/providers/auth-provider";
import { DropdownMenu, DropdownItem } from "@/components/ui/dropdown-menu";
import { Notifications } from "@/components/layout/notifications";
import { Input } from "@/components/ui/input";

export function Header({ onMenuClick }: { onMenuClick?: () => void }) {
  const { profile, logout, selectWorkspace, workspaces, organizations } = useAuth();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);
  const [search, setSearch] = useState("");

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    router.replace("/login");
  };

  return (
    <header className="flex h-14 items-center justify-between gap-4 border-b border-border bg-card px-4">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <button
          type="button"
          className="rounded-md border border-border p-1.5 md:hidden"
          aria-label="Open navigation"
          onClick={onMenuClick}
        >
          ☰
        </button>
        <span className="text-sm font-semibold md:hidden">NEXUS AI</span>
        <Breadcrumbs />
        <form
          className="hidden max-w-sm flex-1 md:block"
          onSubmit={(event) => {
            event.preventDefault();
            router.push("/search");
          }}
        >
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search knowledge…"
            aria-label="Global search"
            className="h-9"
          />
        </form>
      </div>

      <div className="flex items-center gap-2">
        {organizations.length > 1 ? (
          <select
            aria-label="Organization"
            className="hidden h-9 rounded-md border border-input bg-card px-2 text-xs lg:block"
            value={profile?.organization.id ?? ""}
            onChange={() => {
              // Organization membership is bound to the access token; switching
              // organizations requires signing in to that organization.
            }}
          >
            {organizations.map((organization) => (
              <option key={organization.id} value={organization.id}>
                {organization.name}
              </option>
            ))}
          </select>
        ) : null}

        {workspaces.length > 1 ? (
          <select
            aria-label="Workspace"
            className="h-9 rounded-md border border-input bg-card px-2 text-xs"
            value={profile?.workspace?.id ?? ""}
            onChange={(event) => void selectWorkspace(event.target.value)}
          >
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.name}
              </option>
            ))}
          </select>
        ) : null}

        <Notifications />

        <Link href="/health" className="hidden text-xs text-muted-foreground hover:text-foreground md:block">
          Help
        </Link>

        <ThemeToggle />

        <DropdownMenu
          align="right"
          trigger={
            <button
              type="button"
              className="flex items-center gap-2 rounded-md border border-border bg-card px-2 py-1.5 text-xs hover:bg-muted"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
                {profile?.user.full_name.charAt(0).toUpperCase() ?? "U"}
              </span>
              <span className="hidden max-w-28 truncate lg:block">
                {profile?.user.full_name ?? "Account"}
              </span>
            </button>
          }
        >
          <div className="px-2 py-1.5 text-xs text-muted-foreground">{profile?.user.email}</div>
          <DropdownItem onClick={() => router.push("/settings")}>Settings</DropdownItem>
          <DropdownItem onClick={() => void handleLogout()} disabled={signingOut}>
            {signingOut ? "Signing out…" : "Sign out"}
          </DropdownItem>
        </DropdownMenu>
      </div>
    </header>
  );
}
