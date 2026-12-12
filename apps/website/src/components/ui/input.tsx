import * as React from "react";

import { cn } from "@/lib/utils";

// GOV.UK text input / select: 40px tall, 2px black border, point 19, focused
// state is a 3px yellow outline with an inset 2px black shadow.
const controlClass =
  "h-10 w-full border-2 border-[#0b0c0c] bg-white px-[5px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] placeholder:text-[#858686] focus-visible:outline-[3px] focus-visible:outline-[#1d70b8] focus-visible:outline-offset-0 focus-visible:shadow-[inset_0_0_0_2px_#0b0c0c] disabled:cursor-not-allowed disabled:opacity-50";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, type = "text", ...props }, ref) => (
    <input ref={ref} type={type} className={cn(controlClass, className)} {...props} />
  ),
);
Input.displayName = "Input";

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      controlClass,
      "appearance-none bg-[linear-gradient(45deg,transparent_50%,#0b0c0c_50%),linear-gradient(135deg,#0b0c0c_50%,transparent_50%)] bg-[length:5px_5px,5px_5px] bg-[position:calc(100%-18px)_18px,calc(100%-13px)_18px] bg-no-repeat pr-9",
      className,
    )}
    {...props}
  >
    {children}
  </select>
));
Select.displayName = "Select";

// GOV.UK label: point 19 regular black text with a 5px bottom margin. The
// small bold form is `govuk-label--s` when a dense filter label needs it.
export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return (
    <label
      className={cn("mb-[5px] block font-sans text-[19px] font-normal leading-[25px] text-[#0b0c0c]", className)}
      {...props}
    />
  );
}
