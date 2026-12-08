import type { Metadata } from "next";
import { Suspense } from "react";
import { CraveView } from "@/components/crave/crave-view";

export const metadata: Metadata = { title: "Crave AI" };

export default function CraveAiPage() {
  return (
    <Suspense>
      <CraveView />
    </Suspense>
  );
}
