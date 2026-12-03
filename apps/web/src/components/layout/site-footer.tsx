import Link from "next/link";

import { Container } from "@/components/layout/container";

export function SiteFooter() {
  return (
    <footer className="border-t border-line bg-background">
      <Container className="grid gap-10 py-14 sm:grid-cols-[1.5fr_1fr_1fr]">
        <div>
          <p className="text-sm font-semibold tracking-[0.22em] text-foreground">
            FORESIGHT
          </p>
          <p className="mt-3 max-w-xs text-sm leading-6 text-muted">
            Know what&apos;s coming. Stay ahead of it.
          </p>
          <p className="mt-4 max-w-xs text-xs leading-5 text-muted">
            Private financial intelligence workspaces for small and medium-sized
            businesses.
          </p>
        </div>
        <div>
          <p className="text-xs font-medium tracking-[0.16em] text-muted uppercase">
            Platform
          </p>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li>
              <Link
                href="/#how-it-works"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                How it works
              </Link>
            </li>
            <li>
              <Link
                href="/#features"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                Features
              </Link>
            </li>
            <li>
              <Link
                href="/#about"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                About
              </Link>
            </li>
          </ul>
        </div>
        <div>
          <p className="text-xs font-medium tracking-[0.16em] text-muted uppercase">
            Workspace
          </p>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li>
              <Link
                href="/login"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                Sign in with Google
              </Link>
            </li>
            <li>
              <Link
                href="/login"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                Get Started
              </Link>
            </li>
            <li>
              <Link
                href="/workspace"
                className="text-foreground/85 transition-colors hover:text-accent"
              >
                Open Workspace
              </Link>
            </li>
          </ul>
        </div>
      </Container>
      <Container className="flex flex-col justify-between gap-2 border-t border-line py-6 text-xs text-muted sm:flex-row sm:items-center">
        <p>
          Row-level isolated workspaces. One business owner cannot access
          another&apos;s records.
        </p>
        <p>Foresight Financial Intelligence</p>
      </Container>
    </footer>
  );
}
