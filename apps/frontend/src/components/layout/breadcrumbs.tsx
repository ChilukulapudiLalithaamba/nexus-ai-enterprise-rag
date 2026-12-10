"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { titleCase } from "@/lib/format";

export function Breadcrumbs() {
  const pathname = usePathname();
  const segments = pathname.split("/").filter(Boolean);

  return (
    <nav aria-label="Breadcrumb" className="hidden text-xs text-muted-foreground md:block">
      <ol className="flex items-center gap-1.5">
        <li>
          <Link href="/dashboard" className="hover:text-foreground">
            NEXUS AI
          </Link>
        </li>
        {segments.map((segment, index) => {
          const href = `/${segments.slice(0, index + 1).join("/")}`;
          const isLast = index === segments.length - 1;
          return (
            <li key={href} className="flex items-center gap-1.5">
              <span aria-hidden="true">/</span>
              {isLast ? (
                <span aria-current="page" className="font-medium text-foreground">
                  {titleCase(segment)}
                </span>
              ) : (
                <Link href={href} className="hover:text-foreground">
                  {titleCase(segment)}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
