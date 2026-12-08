import type { Metadata } from "next";
import { Suspense } from "react";
import { FoodDnaView } from "@/components/food-dna/food-dna-view";

export const metadata: Metadata = { title: "Food DNA" };

export default function FoodDnaPage() {
  return (
    <Suspense>
      <FoodDnaView />
    </Suspense>
  );
}
