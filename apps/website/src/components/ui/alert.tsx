import * as React from "react";

import { cn } from "@/lib/utils";

export function Alert({
  className,
  tone = "info",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { tone?: "info" | "warning" | "danger" | "success" }) {
  const tones = {
    info: "border-primary bg-secondary text-foreground",
    warning: "border-warning bg-warning-bg text-note-ink",
    danger: "border-destructive bg-danger-bg text-danger-deep",
    success: "border-success bg-success-soft text-success-ink",
  } as const;
  return <div role="note" className={cn("border-l-4 p-4", tones[tone], className)} {...props} />;
}

export function AlertTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <p className={cn("mb-1 font-ui text-sm font-bold", className)} {...props} />;
}

export function AlertDescription({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("font-sans text-sm leading-relaxed", className)} {...props} />;
}
