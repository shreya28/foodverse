import type { Metadata } from "next";
import { IntelligenceDashboard } from "@/components/admin/intelligence-dashboard";

export const metadata: Metadata = { title: "Intelligence dashboard", robots: { index: false } };

export default function IntelligencePage() {
  return <IntelligenceDashboard />;
}
