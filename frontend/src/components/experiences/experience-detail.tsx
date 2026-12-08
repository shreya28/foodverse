"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowLeft, CalendarCheck, Check, CheckCircle2, Clock, MapPin, Star, Users } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { FoodImage } from "@/components/food/bits";
import { Button, ButtonLink } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Badge, Card, ErrorState, Field, Input, Select, Skeleton, Textarea } from "@/components/ui/primitives";
import { api, ApiError, errorMessage } from "@/lib/api";
import { usePaymentsEnabled } from "@/lib/queries";
import { type Checkout, payWithRazorpay } from "@/lib/razorpay";
import { CUISINE_LABELS, cn, dateLabel, durationLabel, hhmmTo12, label, rupees } from "@/lib/format";
import type { Booking, Experience } from "@/lib/types";
import { KIND_LABELS, OCCASION_LABELS } from "./shared";

const istDate = (d: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(d);

function dateBounds() {
  const today = new Date();
  const max = new Date(today.getTime() + 60 * 86_400_000);
  return { min: istDate(today), max: istDate(max) };
}

function makeSchema(e: Experience) {
  const { min, max } = dateBounds();
  return z.object({
    group_size: z.coerce
      .number({ message: "Enter a group size." })
      .int("Use a whole number.")
      .min(e.min_group, `This experience needs at least ${e.min_group} people.`)
      .max(e.max_group, `This experience takes up to ${e.max_group} people.`),
    booking_date: z
      .string()
      .min(1, "Pick a date.")
      .refine((v) => v >= min && v <= max, "Choose a date between today and the next 60 days."),
    time_slot: z.string().refine((v) => e.time_slots.includes(v), "Pick a time slot."),
    occasion: z.string().optional(),
    notes: z.string().max(300, "Keep notes under 300 characters.").optional(),
    log_expense: z.boolean(),
  });
}

type FormIn = z.input<ReturnType<typeof makeSchema>>;
type FormOut = z.output<ReturnType<typeof makeSchema>>;

function BookingForm({ e, onBooked }: { e: Experience; onBooked: (b: Booking) => void }) {
  const qc = useQueryClient();
  const paymentsOn = usePaymentsEnabled();
  const { min, max } = dateBounds();
  const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<FormIn, unknown, FormOut>({
    resolver: zodResolver(makeSchema(e)),
    defaultValues: { group_size: Math.max(e.min_group, Math.min(4, e.max_group)), booking_date: "", time_slot: "", occasion: "", notes: "", log_expense: true },
  });
  const errs = form.formState.errors;
  const watched = useWatch({ control: form.control, name: ["group_size", "time_slot"] });
  const size = Number(watched[0]) || 0;
  const slot = watched[1];
  const sizeOk = size >= e.min_group && size <= e.max_group;
  const total = sizeOk ? e.price_per_person * size : null;

  const book = useMutation({
    mutationFn: async (v: FormOut): Promise<Booking | null> => {
      const r = await api.post<{ booking: Booking; payment: Checkout | null }>(`/api/experiences/${e.id}/book`, {
        group_size: v.group_size,
        booking_date: v.booking_date,
        time_slot: v.time_slot,
        occasion: v.occasion || null,
        notes: v.notes ?? "",
        log_expense: v.log_expense,
      });
      if (!r.payment) return r.booking;
      const paid = await payWithRazorpay(r.payment);
      return paid.status === "confirmed" ? { ...r.booking, status: "confirmed" } : null;
    },
    onSuccess: (b) => {
      qc.invalidateQueries({ predicate: (q) => ["experiences", "orders", "pocket", "dashboard"].includes(String(q.queryKey[0])) });
      if (!b) {
        toast("Payment cancelled", { description: "Nothing was booked. You can try again when you're ready." });
        return;
      }
      toast.success(paymentsOn ? "Paid (test) and booked" : "Demo booking confirmed", { description: `Reference ${b.reference}` });
      form.reset();
      onBooked(b);
    },
    onError: (err) => setServerError(err instanceof ApiError ? errorMessage(err) : err instanceof Error ? err.message : "Something went wrong. Please try again."),
  });

  const onSubmit = form.handleSubmit((v) => {
    setServerError(null);
    book.mutate(v);
  });

  return (
    <Card className="p-5 sm:p-6">
      <h2 className="font-display text-lg font-bold">Plan this experience</h2>
      <p className="mt-0.5 text-xs text-ink-500">Demo booking: nothing is sent to the venue.</p>
      <form onSubmit={onSubmit} className="mt-5 space-y-4" noValidate>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Group size" htmlFor="b-size" error={errs.group_size?.message} hint={`${e.min_group}–${e.max_group} people`}>
            <Input id="b-size" type="number" inputMode="numeric" min={e.min_group} max={e.max_group} invalid={!!errs.group_size} {...form.register("group_size")} />
          </Field>
          <Field label="Date" htmlFor="b-date" error={errs.booking_date?.message}>
            <Input id="b-date" type="date" min={min} max={max} invalid={!!errs.booking_date} {...form.register("booking_date")} />
          </Field>
        </div>

        <fieldset>
          <legend className="mb-1.5 text-[13px] font-semibold text-ink-800">Time slot</legend>
          <div className="flex flex-wrap gap-2">
            {e.time_slots.map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={slot === t}
                onClick={() => form.setValue("time_slot", t, { shouldValidate: true })}
                className={cn(
                  "inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-semibold transition-colors",
                  slot === t ? "border-ink-900 bg-ink-900 text-white" : "border-sand-200 bg-white text-ink-700 hover:bg-sand-50",
                )}
              >
                {slot === t && <Check className="size-3.5" aria-hidden />}
                {hhmmTo12(t)}
              </button>
            ))}
          </div>
          {errs.time_slot && (
            <p role="alert" className="mt-1.5 text-xs font-medium text-danger-600">
              {errs.time_slot.message}
            </p>
          )}
        </fieldset>

        <Field label="Occasion (optional)" htmlFor="b-occasion">
          <Select id="b-occasion" {...form.register("occasion")}>
            <option value="">No particular occasion</option>
            {(e.occasions.length ? e.occasions : Object.keys(OCCASION_LABELS)).map((o) => (
              <option key={o} value={o}>
                {OCCASION_LABELS[o] ?? label({}, o)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Notes for the venue (optional)" htmlFor="b-notes" error={errs.notes?.message}>
          <Textarea id="b-notes" rows={2} maxLength={300} placeholder="Dietary needs, cake message…" {...form.register("notes")} />
        </Field>

        <label className="flex cursor-pointer items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 size-4 accent-brand-500" {...form.register("log_expense")} />
          <span>
            <span className="font-semibold">Log my share ({rupees(e.price_per_person)}) in Pocket</span>
            <span className="block text-xs text-ink-500">Only your per-person share is added to your budget.</span>
          </span>
        </label>

        <div className="rounded-2xl bg-sand-50 p-4" aria-live="polite">
          <div className="flex items-baseline justify-between">
            <span className="text-sm text-ink-600">Estimated total</span>
            <span className="font-display text-2xl font-bold tabular">{total != null ? rupees(total) : "—"}</span>
          </div>
          <p className="mt-0.5 text-xs text-ink-500">
            {sizeOk ? `${rupees(e.price_per_person)} × ${size} people. Demo price, paid at the venue.` : `Enter a group of ${e.min_group}–${e.max_group} to see the total.`}
          </p>
        </div>

        {serverError && (
          <p role="alert" className="rounded-xl bg-danger-50 px-3 py-2 text-sm font-medium text-danger-600">
            {serverError}
          </p>
        )}
        <Button type="submit" size="lg" className="w-full" loading={book.isPending}>
          <CalendarCheck className="size-4" /> {paymentsOn ? `Pay (test)${total != null ? ` ${rupees(total)}` : ""} & book` : "Confirm demo booking"}
        </Button>
      </form>
    </Card>
  );
}

export function ExperienceDetail({ slug }: { slug: string }) {
  const [booked, setBooked] = useState<Booking | null>(null);
  const paymentsOn = usePaymentsEnabled();
  const { data: e, isLoading, error, refetch } = useQuery({
    queryKey: ["experiences", "detail", slug],
    queryFn: () => api.get<{ experience: Experience }>(`/api/experiences/${encodeURIComponent(slug)}`).then((r) => r.experience),
  });

  if (error)
    return (
      <div className="space-y-4">
        <ButtonLink href="/experiences" variant="ghost" size="sm">
          <ArrowLeft className="size-4" /> All experiences
        </ButtonLink>
        <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
      </div>
    );
  if (isLoading || !e)
    return (
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
          <Skeleton className="aspect-[16/9] w-full rounded-[24px]" />
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-20 w-full" />
        </div>
        <Skeleton className="h-[520px] rounded-[20px]" />
      </div>
    );

  return (
    <div className="space-y-5">
      <ButtonLink href="/experiences" variant="ghost" size="sm" className="-ml-2">
        <ArrowLeft className="size-4" /> All experiences
      </ButtonLink>
      <div className="grid items-start gap-6 lg:grid-cols-[1.4fr_1fr]">
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }} className="space-y-6">
          <div className="relative overflow-hidden rounded-[24px]">
            <FoodImage src={e.image_url} alt={e.title} className="aspect-[16/9] w-full" sizes="(max-width: 1024px) 100vw, 60vw" priority />
            <div className="absolute left-4 top-4 flex gap-1.5">
              <Badge tone="white">{KIND_LABELS[e.kind]}</Badge>
              {e.is_demo && <Badge tone="dark">Demo listing</Badge>}
            </div>
          </div>
          <div>
            <h1 className="font-display text-3xl font-extrabold leading-tight">{e.title}</h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-500">
              <span className="inline-flex items-center gap-1">
                <MapPin className="size-3.5" aria-hidden /> {e.venue_name}, {e.area}
              </span>
              {e.demo_rating != null && (
                <span className="inline-flex items-center gap-1" title="Demo rating (simulated)">
                  <Star className="size-3.5 fill-success-600 text-success-600" aria-hidden /> {e.demo_rating.toFixed(1)} (demo rating)
                </span>
              )}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { k: "Per person", v: rupees(e.price_per_person) },
              { k: "Group", v: `${e.min_group}–${e.max_group}`, icon: Users },
              { k: "Duration", v: durationLabel(e.duration_minutes), icon: Clock },
              { k: "Cuisine", v: label(CUISINE_LABELS, e.cuisine) },
            ].map((s) => (
              <div key={s.k} className="rounded-2xl border border-sand-200 bg-white px-3 py-3">
                <p className="text-2xs text-ink-500">{s.k}</p>
                <p className="font-display text-base font-bold">{s.v}</p>
              </div>
            ))}
          </div>
          <p className="text-[15px] leading-relaxed text-ink-700">{e.description}</p>
          {e.highlights.length > 0 && (
            <section>
              <h2 className="mb-2 text-sm font-bold">Highlights</h2>
              <ul className="grid gap-2 sm:grid-cols-2">
                {e.highlights.map((h) => (
                  <li key={h} className="flex items-center gap-2 rounded-xl bg-brand-50/70 px-3 py-2 text-sm">
                    <Check className="size-4 shrink-0 text-brand-600" aria-hidden /> {h}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {e.occasions.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              <span className="text-xs text-ink-500">Good for:</span>
              {e.occasions.map((o) => (
                <Badge key={o}>{OCCASION_LABELS[o] ?? label({}, o)}</Badge>
              ))}
            </div>
          )}
          <div className="flex flex-wrap gap-2 text-xs text-ink-500">
            <span>Time slots: {e.time_slots.map(hhmmTo12).join(" · ")}</span>
          </div>
        </motion.div>
        <div className="lg:sticky lg:top-36">
          <BookingForm e={e} onBooked={setBooked} />
        </div>
      </div>

      <Modal open={!!booked} onOpenChange={(o) => !o && setBooked(null)} title="Booking confirmed" size="sm" hideHeader>
        {booked && (
          <div className="space-y-5 p-6 text-center">
            <span className="mx-auto grid size-14 place-items-center rounded-full bg-success-50 text-success-600">
              <CheckCircle2 className="size-7" />
            </span>
            <div>
              <h2 className="font-display text-xl font-bold">You&apos;re all set</h2>
              <p className="mt-1 text-sm text-ink-500">{booked.experience.title}</p>
            </div>
            <div className="rounded-2xl border border-dashed border-brand-300 bg-brand-50 px-4 py-4">
              <p className="text-2xs font-semibold uppercase tracking-wider text-brand-700">Booking reference</p>
              <p className="font-display text-3xl font-extrabold tracking-widest">{booked.reference}</p>
              <p className="mt-1 text-xs text-ink-600">
                {dateLabel(booked.booking_date, { weekday: "short", day: "numeric", month: "short" })} · {hhmmTo12(booked.time_slot)} · {booked.group_size} people · {rupees(booked.total)}
              </p>
            </div>
            <p role="note" className="rounded-xl bg-warning-50 px-3 py-2 text-xs font-medium text-warning-600">
              {paymentsOn
                ? "Demo booking: paid with a Razorpay test payment (no real money). Nothing is booked with the venue."
                : "Demo booking: nothing is booked with the venue and no payment is taken."}
            </p>
            <div className="flex gap-2">
              <Button variant="outline" className="flex-1" onClick={() => setBooked(null)}>
                Done
              </Button>
              <ButtonLink href="/orders?tab=bookings" className="flex-1">
                View my plans
              </ButtonLink>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
