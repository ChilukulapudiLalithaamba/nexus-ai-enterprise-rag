"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  AnalyticsIcon,
  ApprovalsIcon,
  AuditIcon,
  ChatIcon,
  DashboardIcon,
  DocumentsIcon,
  LibraryIcon,
  OrganizationIcon,
  ResearchIcon,
  SettingsIcon,
} from "@/components/layout/icons";
import { useAuth } from "@/components/providers/auth-provider";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: DashboardIcon, permission: null },
  { href: "/chat", label: "AI workspace", icon: ChatIcon, permission: "chat:execute" },
  { href: "/library", label: "Knowledge library", icon: LibraryIcon, permission: "document:read" },
  { href: "/documents", label: "Documents", icon: DocumentsIcon, permission: "document:read" },
  { href: "/research", label: "Research & agents", icon: ResearchIcon, permission: "agent:read" },
  { href: "/approvals", label: "Approval center", icon: ApprovalsIcon, permission: "approval:decide" },
  { href: "/analytics", label: "Analytics", icon: AnalyticsIcon, permission: "agent:read" },
  { href: "/observability", label: "Observability", icon: AnalyticsIcon, permission: "agent:read" },
  { href: "/evaluation", label: "Evaluation", icon: AnalyticsIcon, permission: "evaluation:run" },
  { href: "/audit", label: "Activity & audit", icon: AuditIcon, permission: "audit:read" },
  { href: "/organization", label: "Organization", icon: OrganizationIcon, permission: "org:read" },
  { href: "/settings", label: "Settings", icon: SettingsIcon, permission: null },
];

export function Sidebar() {
  const pathname = usePathname();
  const { profile } = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => item.permission === null || profile?.permissions.includes(item.permission),
  );

  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-card md:flex">
      <div className="flex h-14 items-center gap-2 border-b border-border px-4">
        <span className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-sm font-bold text-primary-foreground">
          N
        </span>
        <div className="leading-tight">
          <p className="text-sm font-semibold">NEXUS AI</p>
          <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
            Knowledge intelligence
          </p>
        </div>
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-0.5 p-2">
        {visibleItems.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          const IconComponent = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-accent font-medium text-accent-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              <IconComponent />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-border p-3">
        <p className="truncate text-xs font-medium">{profile?.organization.name ?? "—"}</p>
        <p className="truncate text-[11px] text-muted-foreground">
          {profile?.workspace?.name ?? "No workspace"}
        </p>
      </div>
    </aside>
  );
}

export function MobileSidebar({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { profile } = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => item.permission === null || profile?.permissions.includes(item.permission),
  );
  return (
    <nav aria-label="Mobile navigation" className="space-y-1">
      {visibleItems.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        const IconComponent = item.icon;
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm ${
              active ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground"
            }`}
          >
            <IconComponent />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function MobileNav() {
  const pathname = usePathname();
  const { profile } = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => item.permission === null || profile?.permissions.includes(item.permission),
  );
  return (
    <nav
      aria-label="Main navigation"
      className="flex gap-1 overflow-x-auto border-b border-border bg-card px-2 py-2 md:hidden"
    >
      {visibleItems.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs",
              active ? "bg-accent text-accent-foreground" : "text-muted-foreground",
            )}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
