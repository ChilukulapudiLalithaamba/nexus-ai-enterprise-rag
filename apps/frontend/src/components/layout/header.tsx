"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function Header() {
  const { profile, logout } = useAuth();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    router.replace("/login");
  };

  return (
    <header className="flex h-14 items-center justify-between gap-4 border-b border-border bg-card px-4">
      <div className="flex items-center gap-3">
        <span className="text-sm font-semibold md:hidden">NEXUS AI</span>
        <Breadcrumbs />
      </div>

      <div className="flex items-center gap-2">
        {profile ? (
          <Badge variant="outline" className="hidden lg:inline-flex">
            {profile.membership.role.replace(/_/g, " ")}
          </Badge>
        ) : null}
        <ThemeToggle />
        <Button variant="outline" size="sm" onClick={handleLogout} loading={signingOut}>
          Sign out
        </Button>
      </div>
    </header>
  );
}
