import type { Metadata } from "next";
import { Suspense } from "react";
import { DiscoverView } from "@/components/discover/discover-view";

export const metadata: Metadata = { title: "24/7 Discover" };

export default function DiscoverPage() {
  return (
    <Suspense>
      <DiscoverView />
    </Suspense>
  );
}
