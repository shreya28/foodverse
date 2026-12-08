"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, Database, Info, KeyRound, LogOut, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { api, ApiError, errorMessage } from "@/lib/api";
import { cn } from "@/lib/format";
import { keys, useMe, useMeta } from "@/lib/queries";
import type { User } from "@/lib/types";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Card, ErrorState, Field, Input, SectionHeader, Select, Skeleton } from "@/components/ui/primitives";

const profileSchema = z.object({
  full_name: z.string().trim().min(2, "Enter your name.").max(120),
  hostel: z.string().trim().max(80),
  department: z.string().trim().max(80),
  year_of_study: z.string(),
});

type ProfileValues = z.infer<typeof profileSchema>;

function ProfileForm({ user }: { user: User }) {
  const qc = useQueryClient();
  const form = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      full_name: user.full_name,
      hostel: user.profile.hostel ?? "",
      department: user.profile.department ?? "",
      year_of_study: user.profile.year_of_study ? String(user.profile.year_of_study) : "",
    },
  });
  const errs = form.formState.errors;

  const onSubmit = form.handleSubmit(async (v) => {
    try {
      const { user: updated } = await api.put<{ user: User }>("/api/students/me", {
        full_name: v.full_name,
        hostel: v.hostel || null,
        department: v.department || null,
        year_of_study: v.year_of_study ? Number(v.year_of_study) : null,
      });
      qc.setQueryData(keys.me, updated);
      form.reset({ ...v });
      toast.success("Profile updated");
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });

  return (
    <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <Field label="Full name" htmlFor="pf-name" error={errs.full_name?.message} className="sm:col-span-2">
        <Input id="pf-name" autoComplete="name" invalid={!!errs.full_name} {...form.register("full_name")} />
      </Field>
      <Field label="Hostel or residence" htmlFor="pf-hostel" error={errs.hostel?.message} hint="Optional. Helps with pickup distance later.">
        <Input id="pf-hostel" placeholder="e.g. Day scholar" {...form.register("hostel")} />
      </Field>
      <Field label="Department" htmlFor="pf-dept" error={errs.department?.message} hint="Optional.">
        <Input id="pf-dept" placeholder="e.g. CSE" {...form.register("department")} />
      </Field>
      <Field label="Year of study" htmlFor="pf-year">
        <Select id="pf-year" {...form.register("year_of_study")}>
          <option value="">Prefer not to say</option>
          {[1, 2, 3, 4, 5, 6].map((y) => (
            <option key={y} value={y}>
              Year {y}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Campus" htmlFor="pf-campus">
        <Input id="pf-campus" value={user.profile.campus} disabled readOnly />
      </Field>
      <div className="sm:col-span-2">
        <Button type="submit" loading={form.formState.isSubmitting} disabled={!form.formState.isDirty}>
          Save profile
        </Button>
      </div>
    </form>
  );
}

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z
      .string()
      .min(10, "Use at least 10 characters.")
      .max(128)
      .regex(/[A-Za-z]/, "Include at least one letter.")
      .regex(/\d/, "Include at least one number."),
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords don't match." })
  .refine((v) => v.new_password !== v.current_password, { path: ["new_password"], message: "Choose a password different from your current one." });

function PasswordForm() {
  const router = useRouter();
  const form = useForm<z.infer<typeof passwordSchema>>({ resolver: zodResolver(passwordSchema), defaultValues: { current_password: "", new_password: "", confirm: "" } });
  const errs = form.formState.errors;

  const onSubmit = form.handleSubmit(async ({ current_password, new_password }) => {
    try {
      await api.post("/api/auth/password", { current_password, new_password });
      form.reset();
      toast.success("Password changed", { description: "Other devices have been signed out." });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        toast.error("Your session ended. Please log in again.");
        router.replace("/login");
        return;
      }
      if (e instanceof ApiError && e.code === "invalid_password") {
        form.setError("current_password", { message: e.message });
        return;
      }
      toast.error(errorMessage(e));
    }
  });

  return (
    <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <Field label="Current password" htmlFor="pw-current" error={errs.current_password?.message} className="sm:col-span-2">
        <Input id="pw-current" type="password" autoComplete="current-password" invalid={!!errs.current_password} {...form.register("current_password")} />
      </Field>
      <Field label="New password" htmlFor="pw-new" error={errs.new_password?.message} hint="At least 10 characters, with a letter and a number.">
        <Input id="pw-new" type="password" autoComplete="new-password" invalid={!!errs.new_password} {...form.register("new_password")} />
      </Field>
      <Field label="Confirm new password" htmlFor="pw-confirm" error={errs.confirm?.message}>
        <Input id="pw-confirm" type="password" autoComplete="new-password" invalid={!!errs.confirm} {...form.register("confirm")} />
      </Field>
      <div className="sm:col-span-2">
        <Button type="submit" variant="dark" loading={form.formState.isSubmitting}>
          Change password
        </Button>
        <p className="mt-2 text-xs text-ink-500">Changing your password signs out every other device. This one stays signed in.</p>
      </div>
    </form>
  );
}

function StatusRow({ icon: Icon, title, value, ok, note }: { icon: typeof Bot; title: string; value: string; ok: boolean; note: string }) {
  return (
    <div className="flex items-start gap-3 rounded-2xl bg-sand-50 p-3.5">
      <span className={cn("grid size-9 shrink-0 place-items-center rounded-xl", ok ? "bg-success-50 text-success-700" : "bg-white text-ink-600")}>
        <Icon className="size-4" />
      </span>
      <div className="min-w-0">
        <p className="text-xs text-ink-500">{title}</p>
        <p className="text-sm font-semibold">{value}</p>
        <p className="mt-0.5 text-xs text-ink-500">{note}</p>
      </div>
    </div>
  );
}

export function ProfileView() {
  const { data: me, isLoading, error, refetch } = useMe();
  const { data: meta } = useMeta();
  const router = useRouter();
  const qc = useQueryClient();
  const [confirmLogout, setConfirmLogout] = useState(false);

  const logout = useMutation({
    mutationFn: () => api.post("/api/auth/logout"),
    onSettled: () => {
      qc.clear();
      router.replace("/login");
    },
  });

  if (error) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center gap-4">
        <span className="grid size-16 place-items-center rounded-2xl bg-ink-900 font-display text-xl font-bold text-white">
          {me?.full_name
            .split(" ")
            .map((p) => p[0])
            .slice(0, 2)
            .join("")
            .toUpperCase() ?? <UserRound className="size-6" />}
        </span>
        <div className="min-w-0 flex-1">
          {isLoading || !me ? (
            <>
              <Skeleton className="h-7 w-48" />
              <Skeleton className="mt-2 h-4 w-64" />
            </>
          ) : (
            <>
              <h1 className="flex flex-wrap items-center gap-2 font-display text-2xl font-extrabold sm:text-3xl">
                {me.full_name} {me.is_demo && <Badge tone="brand">Demo account</Badge>}
              </h1>
              <p className="truncate text-sm text-ink-500">
                {me.email} · {me.profile.campus}
              </p>
            </>
          )}
        </div>
        <div className="flex gap-2">
          <ButtonLink href="/food-dna" variant="outline" size="sm">
            Food DNA
          </ButtonLink>
          {confirmLogout ? (
            <>
              <Button variant="danger" size="sm" onClick={() => logout.mutate()} loading={logout.isPending}>
                Confirm log out
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirmLogout(false)}>
                Cancel
              </Button>
            </>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setConfirmLogout(true)}>
              <LogOut className="size-3.5" /> Log out
            </Button>
          )}
        </div>
      </div>

      {me?.is_demo && (
        <p role="note" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-700">
          You&apos;re using the shared demo account. It holds sample data only, so please don&apos;t enter real personal details here.
        </p>
      )}

      <Card className="p-5 sm:p-6">
        <SectionHeader title="Profile" description="Only what's needed to personalise your campus food experience." />
        {me ? <ProfileForm key={me.id + me.full_name} user={me} /> : <Skeleton className="h-48" />}
      </Card>

      <Card className="p-5 sm:p-6">
        <SectionHeader title={<span className="inline-flex items-center gap-2"><KeyRound className="size-4 text-brand-500" /> Password</span>} />
        <PasswordForm />
      </Card>

      <Card id="about" className="scroll-mt-32 p-5 sm:p-6">
        <SectionHeader eyebrow="About" title="About this prototype" />
        <div className="mb-5 grid gap-3 sm:grid-cols-2">
          {meta ? (
            <>
              <StatusRow icon={Database} title="Food data source" value={meta.data_source.label} ok={meta.data_source.mode === "mcp"} note={meta.data_source.note} />
              <StatusRow
                icon={Bot}
                title="Crave AI engine"
                value={meta.ai.enabled ? `Language model (${meta.ai.provider})` : "Rule-based engine"}
                ok={meta.ai.enabled}
                note={meta.ai.enabled ? "Understands requests with an LLM; ranking and facts still come from FoodVerse data." : "No AI provider configured. Requests are parsed with transparent rules."}
              />
            </>
          ) : (
            <>
              <Skeleton className="h-24" />
              <Skeleton className="h-24" />
            </>
          )}
        </div>
        <ul className="space-y-2.5 text-sm text-ink-700">
          {[
            "Swiggy FoodVerse is an independent concept prototype. It is not an official Swiggy product or service.",
            "Restaurants, menus, prices, ratings and opening hours are demo data for the SRMIST Kattankulathur pilot unless a result is clearly labelled live (Swiggy MCP mode).",
            "Nutrition and allergen values are estimates, not verified facts. Always check with the kitchen if you have an allergy.",
            "Crave AI uses a language model only when one is configured; otherwise it uses a rule-based engine. Either way it only recommends dishes that exist in the catalogue, and never invents prices, nutrition or availability.",
            "No real orders, payments, Last Call reservations or experience bookings are made. Confirmations are demonstrations.",
            "FoodVerse stores only the minimum needed to personalise this prototype: your profile, Food DNA, budget and the actions you take here.",
          ].map((t) => (
            <li key={t} className="flex gap-2.5">
              <Info className="mt-0.5 size-4 shrink-0 text-ink-400" aria-hidden /> {t}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
