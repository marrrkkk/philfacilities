import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

// GOV.UK button translated to a shadcn variant API: 16px regular labels, 8px/7px
// vertical padding, 2px transparent border, 0 2px 0 shade shadow, pressed
// state shifts down 2px, focus is the yellow focused-text state. The default
// (primary in old markup) is the brand-blue action button (palette is blue + neutrals only).
const focus =
  "focus-visible:border-[#1d70b8] focus-visible:bg-[#1d70b8] focus-visible:text-white focus-visible:shadow-[0_2px_0_#0b0c0c] focus-visible:outline-[3px] focus-visible:outline-transparent";

const buttonVariants = cva(
  cn(
    "relative inline-flex items-center justify-center gap-2 whitespace-nowrap border-2 border-transparent px-[10px] pb-[7px] pt-2 text-center align-top font-sans text-base leading-[20px] no-underline transition-none disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-5 [&_svg]:shrink-0",
    focus,
  ),
  {
    variants: {
      variant: {
        primary:
          "bg-[#1d70b8] text-white shadow-[0_2px_0_#0f385c] hover:bg-[#16548a] hover:text-white active:top-[2px]",
        blue:
          "bg-[#1d70b8] text-white shadow-[0_2px_0_#0f385c] hover:bg-[#16548a] hover:text-white active:top-[2px]",
        outline:
          "bg-[#f3f2f1] text-[#0b0c0c] shadow-[0_2px_0_#858686] hover:bg-[#cecece] hover:text-[#0b0c0c] active:top-[2px]",
        ghost:
          "border-transparent bg-transparent text-[#1a65a6] shadow-none hover:bg-transparent hover:text-[#0f385c] hover:underline active:top-0",
        light:
          "bg-white text-[#1d70b8] shadow-[0_2px_0_#0f385c] hover:bg-[#f4f8fb] hover:text-[#1d70b8] active:top-[2px]",
        headerGhost:
          "border-white/60 bg-transparent text-white shadow-none hover:border-white hover:bg-white/10 hover:text-white active:top-0",
        destructive:
          "bg-[#0f385c] text-white shadow-[0_2px_0_#0b0c0c] hover:bg-[#0b2a45] hover:text-white active:top-[2px]",
        link: "h-auto border-transparent bg-transparent p-0 text-[#1a65a6] shadow-none underline visited:text-[#54319f] hover:text-[#0f385c] active:top-0",
      },
      size: {
        default: "",
        sm: "px-[10px] pb-[5px] pt-[6px] text-base leading-[20px] [&_svg]:size-4",
        lg: "px-4 pb-[10px] pt-[11px] text-[24px] leading-6 [&_svg]:size-5",
        icon: "size-10 px-0 pb-0 pt-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  },
);

interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  ),
);
Button.displayName = "Button";

export { buttonVariants };
