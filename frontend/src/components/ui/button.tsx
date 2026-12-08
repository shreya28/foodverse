import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { forwardRef } from "react";
import { cn } from "@/lib/format";

export const buttonStyles = cva(
  "relative inline-flex select-none items-center justify-center gap-2 whitespace-nowrap font-semibold transition-[background-color,border-color,color,box-shadow,transform] duration-200 ease-out active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500",
  {
    variants: {
      variant: {
        primary: "bg-brand-500 text-white shadow-brand hover:bg-brand-600",
        dark: "bg-ink-900 text-white hover:bg-ink-800",
        secondary: "bg-brand-100 text-brand-700 hover:bg-brand-200",
        outline: "border border-sand-200 bg-white text-ink-900 hover:border-sand-300 hover:bg-sand-50",
        ghost: "text-ink-700 hover:bg-sand-100 hover:text-ink-900",
        danger: "bg-danger-50 text-danger-600 hover:bg-danger-600 hover:text-white",
      },
      size: {
        sm: "h-9 rounded-full px-3.5 text-[13px]",
        md: "h-11 rounded-full px-5 text-sm",
        lg: "h-12 rounded-full px-6 text-[15px]",
        icon: "size-10 rounded-full",
        "icon-sm": "size-8 rounded-full",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type Props = React.ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonStyles> & { loading?: boolean };

export const Button = forwardRef<HTMLButtonElement, Props>(function Button(
  { className, variant, size, loading, disabled, children, type = "button", ...rest },
  ref,
) {
  return (
    <button ref={ref} type={type} className={cn(buttonStyles({ variant, size }), className)} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
});

export function ButtonLink({
  href,
  className,
  variant,
  size,
  children,
  ...rest
}: React.ComponentProps<typeof Link> & VariantProps<typeof buttonStyles>) {
  return (
    <Link href={href} className={cn(buttonStyles({ variant, size }), className)} {...rest}>
      {children}
    </Link>
  );
}
