import * as React from "react";

import { cn } from "@/lib/utils";

function Input({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "h-11 w-full rounded-md border border-line bg-surface px-3 text-sm text-foreground outline-none placeholder:text-muted",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
