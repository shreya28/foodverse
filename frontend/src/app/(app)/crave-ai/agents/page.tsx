import type { Metadata } from "next";
import { AgentView } from "@/components/crave/agent-view";

export const metadata: Metadata = { title: "Crave AI agents" };

export default function CraveAgentsPage() {
  return <AgentView />;
}
