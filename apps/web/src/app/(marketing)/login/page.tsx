import { redirect } from "next/navigation";

import { GoogleSignIn } from "@/components/auth/google-sign-in";
import { Container } from "@/components/layout/container";
import { safeNextPath } from "@/lib/auth/redirect";
import { getCurrentUser } from "@/lib/supabase/server";

const errors: Record<string, string> = {
  auth: "Google sign-in did not finish. Start again from this page.",
  config:
    "This environment has no Supabase URL or anon key, so sign-in cannot start.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; next?: string }>;
}) {
  const params = await searchParams;
  const nextPath = safeNextPath(params.next);
  const user = await getCurrentUser();

  if (user) {
    redirect(nextPath);
  }

  const errorMessage = params.error ? errors[params.error] : null;

  return (
    <main className="hero-wash">
      <Container className="grid min-h-[calc(100vh-4rem)] items-center gap-16 py-16 lg:grid-cols-2">
        <div>
          <h1 className="max-w-md font-serif text-5xl leading-tight tracking-tight">
            Your workspace starts with Google.
          </h1>
          <p className="mt-6 max-w-md text-base leading-7 text-muted">
            One account, private to you. After sign-in you will name the business
            whose books Foresight should read. No sample company is created for you.
          </p>
        </div>
        <div className="rounded-lg border border-line bg-surface p-6 shadow-[0_24px_50px_-36px_rgba(20,28,43,0.55)] sm:p-8">
          <h2 className="font-serif text-3xl tracking-tight">Sign in</h2>
          <p className="mt-3 text-sm leading-6 text-muted">
            Foresight uses Supabase Authentication. Google is the only sign-in
            method in this version.
          </p>
          <div className="mt-8">
            <GoogleSignIn nextPath={nextPath} />
          </div>
          {errorMessage ? (
            <p className="mt-4 text-sm leading-6 text-danger" role="alert">
              {errorMessage}
            </p>
          ) : null}
        </div>
      </Container>
    </main>
  );
}
