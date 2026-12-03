import type { ReactNode } from "react";

export function SectionHeading({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="max-w-2xl">
      <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
        {eyebrow}
      </p>
      <h2 className="mt-4 font-serif text-4xl leading-tight tracking-tight text-foreground sm:text-5xl">
        {title}
      </h2>
      {children ? (
        <p className="mt-5 text-base leading-7 text-muted sm:text-lg">{children}</p>
      ) : null}
    </div>
  );
}
