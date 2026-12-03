"use client";

import { useState, useTransition } from "react";

import { deleteBusinessAction } from "@/app/(workspace)/workspace/actions";
import { Button } from "@/components/ui/button";

export function DeleteBusinessSection({
  businessId,
  businessName,
}: {
  businessId: string;
  businessName: string;
}) {
  const [confirming, setConfirming] = useState(false);
  const [isPending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function handleDelete() {
    setError(null);
    startTransition(async () => {
      try {
        await deleteBusinessAction(businessId);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Could not delete this business.",
        );
      }
    });
  }

  return (
    <div className="rounded-lg border border-danger/25 bg-surface p-6 sm:p-8">
      <h2 className="font-serif text-2xl tracking-tight text-foreground">
        Remove business
      </h2>
      <p className="mt-2 max-w-xl text-sm leading-6 text-muted">
        Deleting <span className="font-medium text-foreground">{businessName}</span>{" "}
        permanently removes its profile and any financial records linked to it.
      </p>

      {error ? (
        <p className="mt-3 text-sm text-danger" role="alert">
          {error}
        </p>
      ) : null}

      {!confirming ? (
        <div className="mt-6">
          <Button
            type="button"
            variant="secondary"
            onClick={() => setConfirming(true)}
            className="border-danger/35 text-danger hover:border-danger"
          >
            Delete business
          </Button>
        </div>
      ) : (
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Button
            type="button"
            onClick={handleDelete}
            disabled={isPending}
            className="bg-danger text-primary-foreground hover:bg-danger/90"
          >
            {isPending ? "Deleting..." : "Confirm permanent deletion"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={isPending}
            onClick={() => setConfirming(false)}
          >
            Cancel
          </Button>
        </div>
      )}
    </div>
  );
}
