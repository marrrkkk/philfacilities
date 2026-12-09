import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap border px-4 font-ui text-[15px] font-bold leading-[18px] transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "border-accent bg-accent text-foreground hover:bg-gold-soft",
        blue: "border-primary bg-primary text-white hover:bg-primary-hover",
        outline: "border-border bg-white text-foreground hover:border-primary hover:text-primary",
        ghost: "border-transparent bg-transparent text-current hover:bg-black/5",
        light: "border-white bg-white text-blue-dark hover:bg-secondary",
        headerGhost: "border-white/40 bg-transparent text-white hover:border-white hover:bg-white/10",
        destructive: "border-destructive bg-destructive text-white hover:bg-danger-ink",
        link: "h-auto border-transparent bg-transparent p-0 font-sans text-primary underline underline-offset-4 hover:text-primary-hover",
      },
      size: {
        default: "h-10 px-4",
        sm: "h-9 px-3 text-sm",
        lg: "h-12 px-6 text-base",
        icon: "size-10 px-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  },
);

export interface ButtonProps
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
