import type { ReactNode } from "react";
import Link from "next/link";
import { redirect } from "next/navigation";

import { SignOutButton } from "@/components/auth/sign-out-button";
import { Container } from "@/components/layout/container";
import { getCurrentUser } from "@/lib/supabase/server";

export const metadata = {
  robots: { index: false, follow: false },
};

export default async function WorkspaceLayout({
  children,
}: {
  children: ReactNode;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  return (
    <div className="min-h-full">
      <header className="border-b border-line bg-background/85 backdrop-blur-md">
        <Container className="flex h-16 items-center justify-between gap-4">
          <Link href="/" className="text-sm font-medium tracking-[0.22em]">
            FORESIGHT
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden max-w-48 truncate text-sm text-muted sm:inline">
              {user.email}
            </span>
            <SignOutButton />
          </div>
        </Container>
      </header>
      {children}
    </div>
  );
}
