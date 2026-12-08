import type { Metadata } from "next";

export const metadata: Metadata = { title: "Experiences" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
