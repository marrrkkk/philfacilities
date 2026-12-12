import * as React from "react";

import { cn } from "@/lib/utils";

// GOV.UK tag: uppercase point 19, shade-50 text on tint-80 background, 1px
// radius, no border. Tone names keep the existing call sites; colours map to
// the GOV.UK tag palette (blue, green, grey, orange, red, yellow).
const styles = {
  default: "bg-[#d2e2f1] text-[#0f385c]",
  sun: "bg-[#1d70b8] text-white",
  outline: "bg-[#cecece] text-[#0b0c0c]",
  muted: "bg-[#cecece] text-[#0b0c0c]",
  success: "bg-[#8eb8dc] text-[#0f385c]",
  warning: "bg-[#16548a] text-white",
  danger: "bg-[#0f385c] text-white",
  ink: "bg-[#0b0c0c] text-white",
} as const;

export function Badge({
  className,
  tone = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof styles }) {
  return (
    <span
      className={cn(
        "-mb-[3px] -mt-[2px] inline-block max-w-[160px] px-2 pb-[3px] pt-[2px] font-sans text-[19px] font-normal uppercase leading-[25px] no-underline [overflow-wrap:break-word] [border-radius:1px]",
        styles[tone],
        className,
      )}
      {...props}
    />
  );
}
