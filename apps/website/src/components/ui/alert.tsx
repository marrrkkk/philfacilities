import * as React from "react";

import { cn } from "@/lib/utils";

// GOV.UK notification banner / inset text / error summary, mapped onto the
// existing tone API: info and success are notification banners (5px brand or
// green border), warning is inset text (10px grey left rule), danger is an
// error summary (5px red border, asserted as an alert).
const tones = {
  info: "border-[#1d70b8] bg-white",
  success: "border-[#1d70b8] bg-white",
  warning: "border-l-[10px] border-[#cecece] bg-white",
  danger: "border-[#0f385c] bg-white",
} as const;

export function Alert({
  className,
  tone = "info",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { tone?: "info" | "warning" | "danger" | "success" }) {
  const isInset = tone === "warning";
  return (
    <div
      role={tone === "danger" ? "alert" : "note"}
      className={cn(
        isInset ? "border-y-0 border-r-0 p-[15px]" : "border-[5px] p-[15px] text-[#0b0c0c]",
        tones[tone],
        className,
      )}
      {...props}
    />
  );
}

export function AlertTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <p className={cn("mb-[5px] font-sans text-[19px] font-bold leading-[25px]", className)} {...props} />;
}

export function AlertDescription({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("font-sans text-[19px] leading-[25px]", className)} {...props} />;
}
