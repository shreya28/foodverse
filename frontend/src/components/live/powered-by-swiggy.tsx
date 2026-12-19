import Image from "next/image";
import { cn } from "@/lib/format";

/**
 * Swiggy's required attribution for results that come from Swiggy MCP.
 * Spec (Swiggy Builders Club brand guidelines, 9 Oct 2026):
 *  - official square logo + the exact words "Powered by Swiggy", kept together;
 *  - standard 32 px logo / 16 px text, compact minimum 24 px / 14 px; 8 px gap;
 *  - 8 px clear space on all sides (the padding here; nothing else may sit inside it);
 *  - logo corner radius 20% of its width; full opacity, original colours;
 *  - text contrast at least 4.5:1; logo is decorative because the phrase is live text.
 * Artwork: /brand/swiggy-square.jpg, downloaded unmodified from the guidelines page.
 */
export function PoweredBySwiggy({ compact = false, className }: { compact?: boolean; className?: string }) {
  const size = compact ? 24 : 32;
  return (
    <span className={cn("inline-flex items-center gap-2 p-2", className)} data-testid="powered-by-swiggy">
      <Image src="/brand/swiggy-square.jpg" alt="" width={size} height={size} style={{ borderRadius: size * 0.2 }} aria-hidden />
      <span className="font-semibold text-ink-900" style={{ fontSize: compact ? 14 : 16, lineHeight: 1.25 }}>
        Powered by Swiggy
      </span>
    </span>
  );
}
