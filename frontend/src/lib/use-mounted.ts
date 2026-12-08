import { useSyncExternalStore } from "react";

const noop = () => () => {};

/**
 * True only after hydration. Private pages render their data-driven content client-side,
 * so a Suspense boundary that hydrates late can't mismatch the server HTML when shared
 * queries (meta, context, me) have already resolved in the shell.
 */
export function useMounted() {
  return useSyncExternalStore(noop, () => true, () => false);
}
