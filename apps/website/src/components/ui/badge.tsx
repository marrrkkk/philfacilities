import * as React from "react";

import { cn } from "@/lib/utils";

const styles = {
  default: "border-primary bg-primary text-white",
  sun: "border-accent bg-accent text-blue-dark",
  outline: "border-border bg-white text-foreground",
  muted: "border-border bg-secondary text-muted-foreground",
  success: "border-success bg-success-soft text-success",
  warning: "border-warning bg-warning-bg text-warning-ink",
  danger: "border-destructive bg-danger-bg text-danger-ink",
  ink: "border-foreground bg-foreground text-white",
} as const;

export function Badge({
  className,
  tone = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof styles }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 border px-2 py-1 font-ui text-[11px] font-bold uppercase leading-none tracking-wide",
        styles[tone],
        className,
      )}
      {...props}
    />
  );
}
