"use client";

import { useQuery } from "@tanstack/react-query";
import { Heart } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { BookingList } from "@/components/experiences/booking-list";
import { FoodDetailModal } from "@/components/food/food-detail";
import { FoodGrid } from "@/components/food/food-grid";
import { ReservationList } from "@/components/last-call/reservation-list";
import { ButtonLink } from "@/components/ui/button";
import { EmptyState, ErrorState, Segmented } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import type { FoodItem } from "@/lib/types";

type Tab = "reservations" | "bookings" | "saved";
const TABS: Tab[] = ["reservations", "bookings", "saved"];

function SavedDishes() {
  const { at } = useDemoClock();
  const [open, setOpen] = useState<string | null>(null);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["saved", at],
    queryFn: () => api.get<{ items: FoodItem[] }>("/api/saved", { at }).then((r) => r.items),
  });
  if (error) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  if (data && data.length === 0)
    return (
      <EmptyState
        icon={<Heart className="size-6" />}
        title="No saved dishes yet"
        description="Tap the heart on any dish. Saved dishes also teach your Food DNA what you like."
        action={<ButtonLink href="/discover">Discover dishes</ButtonLink>}
      />
    );
  return (
    <>
      <FoodGrid items={data} loading={isLoading} onOpen={setOpen} count={4} />
      <FoodDetailModal id={open} onClose={() => setOpen(null)} />
    </>
  );
}

export function OrdersView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const fromUrl = params.get("tab") as Tab | null;
  const tab: Tab = fromUrl && TABS.includes(fromUrl) ? fromUrl : "reservations";

  const setTab = (t: Tab) => router.replace(t === "reservations" ? pathname : `${pathname}?tab=${t}`, { scroll: false });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl font-extrabold">Plans &amp; saved</h1>
        <p className="mt-1 text-sm text-ink-500">Your Last Call pickups, experience bookings and favourite dishes. Everything here is demo activity: no real orders or payments.</p>
      </div>
      <Segmented
        ariaLabel="Plans sections"
        value={tab}
        onChange={setTab}
        options={[
          { value: "reservations", label: "Last Call" },
          { value: "bookings", label: "Experiences" },
          { value: "saved", label: "Saved dishes" },
        ]}
      />
      <div role="tabpanel" aria-label={tab}>
        {tab === "reservations" && <ReservationList />}
        {tab === "bookings" && <BookingList />}
        {tab === "saved" && <SavedDishes />}
      </div>
    </div>
  );
}
