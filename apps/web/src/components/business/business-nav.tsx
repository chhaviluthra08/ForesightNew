"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

export function BusinessNav({ businessId }: { businessId: string }) {
  const pathname = usePathname();
  const base = `/workspace/${businessId}`;

  const tabs = [
    { href: base, label: "Overview", exact: true },
    { href: `${base}/upload`, label: "Upload data", exact: false },
    { href: `${base}/forecast`, label: "Forecast", exact: false },
    { href: `${base}/intelligence`, label: "Risks & advice", exact: false },
    { href: `${base}/simulator`, label: "Simulator", exact: false },
    { href: `${base}/settings`, label: "Settings", exact: false },
  ];

  return (
    <nav aria-label="Business sections" className="flex gap-6 overflow-x-auto">
      {tabs.map((tab) => {
        const active = tab.exact
          ? pathname === tab.href
          : pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "whitespace-nowrap border-b-2 py-3 text-sm transition-colors",
              active
                ? "border-accent font-medium text-foreground"
                : "border-transparent text-muted hover:text-foreground",
            )}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
