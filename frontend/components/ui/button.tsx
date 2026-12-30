import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary:
          "bg-cyan-500/15 text-cyan-200 border border-cyan-500/40 hover:bg-cyan-500/25",
        secondary:
          "bg-[#151e2e] text-[#eef2f7] border border-[#2c3b54] hover:bg-[#1b2538]",
        ghost: "text-[#98a6bc] hover:bg-[#151e2e] hover:text-[#eef2f7]",
      },
      size: {
        sm: "h-8 px-3 text-xs",
        md: "h-9 px-3.5",
      },
    },
    defaultVariants: {
      variant: "secondary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export function Button({ className, variant, size, ...props }: ButtonProps) {
  return (
    <button className={cn(buttonVariants({ variant, size }), className)} {...props} />
  );
}
