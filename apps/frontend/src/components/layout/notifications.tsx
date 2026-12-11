"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { DropdownMenu, DropdownItem } from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";

interface NotificationItem {
  id: string;
  title: string;
  detail: string;
}

export function Notifications() {
  const { api, hasPermission } = useAuth();
  const [items, setItems] = useState<NotificationItem[]>([]);

  useEffect(() => {
    let active = true;

    const load = async () => {
      const next: NotificationItem[] = [];
      try {
        if (hasPermission("approval:decide")) {
          const approvals = await api.listApprovals("pending");
          if (approvals.length > 0) {
            next.push({
              id: "approvals",
              title: "Approvals waiting",
              detail: `${approvals.length} pending approval request(s)`,
            });
          }
        }
      } catch {
        // Ignore notification fetch failures.
      }
      if (active) setItems(next);
    };

    void load();
    const interval = window.setInterval(() => void load(), 30000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [api, hasPermission]);

  return (
    <DropdownMenu
      trigger={
        <Button variant="ghost" size="icon" aria-label="Notifications">
          🔔{items.length > 0 ? "•" : ""}
        </Button>
      }
    >
      {items.length === 0 ? (
        <div className="px-2 py-1.5 text-xs text-muted-foreground">No new notifications</div>
      ) : (
        items.map((item) => (
          <DropdownItem key={item.id}>
            <div>
              <p className="text-xs font-medium">{item.title}</p>
              <p className="text-[10px] text-muted-foreground">{item.detail}</p>
            </div>
          </DropdownItem>
        ))
      )}
    </DropdownMenu>
  );
}
