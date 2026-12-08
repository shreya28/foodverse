"use client";

import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { Dialog as D } from "radix-ui";
import { cn } from "@/lib/format";

/**
 * Accessible modal (Radix: focus trap, Esc, aria) with a gentle scale/fade.
 * On small screens it docks to the bottom as a sheet.
 */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  className,
  hideHeader,
  size = "md",
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  className?: string;
  hideHeader?: boolean;
  size?: "sm" | "md" | "lg" | "xl";
}) {
  const width = { sm: "sm:max-w-md", md: "sm:max-w-lg", lg: "sm:max-w-2xl", xl: "sm:max-w-4xl" }[size];
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <AnimatePresence>
        {open && (
          <D.Portal forceMount>
            <D.Overlay asChild forceMount>
              <motion.div
                className="fixed inset-0 z-50 bg-ink-950/45 backdrop-blur-[2px]"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
              />
            </D.Overlay>
            <D.Content asChild forceMount aria-describedby={description ? undefined : undefined}>
              <motion.div
                className={cn(
                  "fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-[28px] bg-white shadow-lift focus:outline-none",
                  "sm:inset-x-auto sm:bottom-auto sm:left-1/2 sm:top-1/2 sm:w-[calc(100%-2rem)] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-[24px]",
                  width,
                  className,
                )}
                initial={{ opacity: 0, y: 24, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 16, scale: 0.98 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
              >
                {hideHeader ? (
                  <D.Title className="sr-only">{title}</D.Title>
                ) : (
                  <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-sand-100 bg-white/95 px-6 pb-4 pt-5 backdrop-blur">
                    <div>
                      <D.Title className="font-display text-lg font-bold">{title}</D.Title>
                      {description && <D.Description className="mt-0.5 text-sm text-ink-500">{description}</D.Description>}
                    </div>
                    <D.Close className="grid size-9 shrink-0 place-items-center rounded-full text-ink-500 transition-colors hover:bg-sand-100 hover:text-ink-900" aria-label="Close">
                      <X className="size-4" />
                    </D.Close>
                  </div>
                )}
                {hideHeader && description && <D.Description className="sr-only">{description}</D.Description>}
                {children}
              </motion.div>
            </D.Content>
          </D.Portal>
        )}
      </AnimatePresence>
    </D.Root>
  );
}

export const ModalClose = D.Close;
