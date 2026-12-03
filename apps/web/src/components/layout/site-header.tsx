import Link from "next/link";

import { Container } from "@/components/layout/container";
import { Button } from "@/components/ui/button";
import { getCurrentUser } from "@/lib/supabase/server";

export async function SiteHeader() {
  const user = await getCurrentUser();

  return (
    <header className="sticky top-0 z-30 border-b border-line/80 bg-background/85 backdrop-blur-md">
      <Container className="flex h-16 items-center justify-between gap-2 sm:gap-4">
        <Link
          href="/"
          className="inline-flex shrink-0 items-center gap-2 text-xs font-semibold tracking-[0.16em] text-foreground sm:gap-2.5 sm:text-sm sm:tracking-[0.22em]"
        >
          <span
            aria-hidden="true"
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-line bg-gradient-to-br from-blue-soft to-lavender text-xs font-semibold tracking-normal text-foreground"
          >
            F
          </span>
          <span>FORESIGHT</span>
        </Link>

        <div className="flex shrink-0 items-center gap-2 sm:gap-7">
          <nav
            className="hidden items-center gap-6 md:flex"
            aria-label="Primary"
          >
            <Link
              href="/#how-it-works"
              className="text-sm text-muted transition-colors hover:text-foreground"
            >
              How it works
            </Link>
            <Link
              href="/#features"
              className="text-sm text-muted transition-colors hover:text-foreground"
            >
              Features
            </Link>
            <Link
              href="/#about"
              className="text-sm text-muted transition-colors hover:text-foreground"
            >
              About
            </Link>
          </nav>

          <div className="flex items-center gap-1.5 sm:gap-3">
            {user ? (
              <Button asChild size="default" className="h-9 px-3 text-xs sm:h-11 sm:px-4 sm:text-sm">
                <Link href="/workspace">Workspace</Link>
              </Button>
            ) : (
              <>
                <Button
                  asChild
                  variant="ghost"
                  className="h-9 px-2 text-xs sm:h-11 sm:px-3.5 sm:text-sm"
                >
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild size="default" className="h-9 px-3 text-xs sm:h-11 sm:px-4 sm:text-sm">
                  <Link href="/login">Get Started</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </Container>
    </header>
  );
}
