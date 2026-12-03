"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { safeNextPath } from "@/lib/auth/redirect";
import { isSupabaseConfigured } from "@/lib/env";
import { createClient } from "@/lib/supabase/client";

export function GoogleSignIn({ nextPath }: { nextPath?: string }) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const configured = isSupabaseConfigured();
  const destination = safeNextPath(nextPath);

  async function signIn() {
    setPending(true);
    setMessage(null);
    const supabase = createClient();
    const redirectTo = `${window.location.origin}/auth/callback?next=${encodeURIComponent(destination)}`;
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo,
        queryParams: { prompt: "select_account" },
      },
    });

    if (error) {
      setPending(false);
      setMessage(error.message);
    }
  }

  return (
    <div className="space-y-4">
      <Button
        type="button"
        size="lg"
        className="w-full"
        onClick={signIn}
        disabled={!configured || pending}
      >
        {pending ? "Redirecting to Google" : "Continue with Google"}
      </Button>
      {configured ? null : (
        <p className="text-sm leading-6 text-muted">
          Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY, then
          enable the Google provider in Supabase. The anon key is public. The
          service role key stays on the API.
        </p>
      )}
      {message ? <p className="text-sm leading-6 text-danger">{message}</p> : null}
    </div>
  );
}
