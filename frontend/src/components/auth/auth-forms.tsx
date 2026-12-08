"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Eye, EyeOff, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, ApiError, errorMessage } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import type { User } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/primitives";

/** Only allow same-site relative redirects after login (prevents open redirects). */
export function safeNext(next: string | null, fallback: string) {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : fallback;
}

function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <motion.p initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} role="alert" className="rounded-xl bg-danger-50 px-3.5 py-2.5 text-sm font-medium text-danger-600">
      {message}
    </motion.p>
  );
}

function PasswordInput(props: React.ComponentProps<typeof Input>) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <Input {...props} type={show ? "text" : "password"} className="pr-11" />
      <button type="button" onClick={() => setShow((s) => !s)} className="absolute right-1.5 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-ink-500 hover:bg-sand-100" aria-label={show ? "Hide password" : "Show password"}>
        {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
      </button>
    </div>
  );
}

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const form = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });
  const { data: existing } = useMe();

  // Already signed in with a valid session: skip the form.
  useEffect(() => {
    if (existing) router.replace(safeNext(params.get("next"), "/"));
  }, [existing, router, params]);

  function done(user: User) {
    qc.setQueryData(keys.me, user);
    router.replace(user.onboarding_completed ? safeNext(params.get("next"), "/") : "/food-dna?onboarding=1");
    router.refresh();
  }

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      const { user } = await api.post<{ user: User }>("/api/auth/login", values);
      done(user);
    } catch (e) {
      setError(errorMessage(e));
    }
  });

  async function demo() {
    setError(null);
    setDemoBusy(true);
    try {
      const { user } = await api.post<{ user: User }>("/api/auth/demo");
      done(user);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? e.message : errorMessage(e));
      setDemoBusy(false);
    }
  }

  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">Welcome back</h1>
      <p className="mt-1.5 text-sm text-ink-500">Log in to see what&apos;s worth eating right now.</p>

      <Button variant="dark" size="lg" className="mt-7 w-full" onClick={demo} loading={demoBusy}>
        <Sparkles className="size-4" /> Try the demo student account
      </Button>
      <p className="mt-2 text-center text-xs text-ink-500">Sample profile with demo data. Nothing real is ordered or paid.</p>

      <div className="my-6 flex items-center gap-3 text-xs text-ink-400">
        <span className="h-px flex-1 bg-sand-200" /> or with email <span className="h-px flex-1 bg-sand-200" />
      </div>

      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <FormError message={error} />
        <Field label="Email" htmlFor="email" error={form.formState.errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" invalid={!!form.formState.errors.email} {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={form.formState.errors.password?.message}>
          <PasswordInput id="password" autoComplete="current-password" invalid={!!form.formState.errors.password} {...form.register("password")} />
        </Field>
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>
          Log in
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-ink-500">
        New to FoodVerse?{" "}
        <Link href="/signup" className="font-semibold text-brand-600 hover:underline">
          Create an account
        </Link>
      </p>
    </div>
  );
}

const signupSchema = z
  .object({
    full_name: z.string().trim().min(2, "Enter your name."),
    email: z.string().trim().email("Enter a valid email address."),
    password: z
      .string()
      .min(10, "Use at least 10 characters.")
      .regex(/[A-Za-z]/, "Include at least one letter.")
      .regex(/\d/, "Include at least one number."),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords don't match." });

export function SignupForm() {
  const router = useRouter();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const form = useForm<z.infer<typeof signupSchema>>({ resolver: zodResolver(signupSchema), defaultValues: { full_name: "", email: "", password: "", confirm: "" } });
  const errs = form.formState.errors;

  const onSubmit = form.handleSubmit(async ({ full_name, email, password }) => {
    setError(null);
    try {
      const { user } = await api.post<{ user: User }>("/api/auth/register", { full_name, email, password });
      qc.setQueryData(keys.me, user);
      router.replace("/food-dna?onboarding=1");
      router.refresh();
    } catch (e) {
      setError(errorMessage(e));
    }
  });

  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">Create your account</h1>
      <p className="mt-1.5 text-sm text-ink-500">Two minutes to set up your Food DNA. Then FoodVerse does the deciding.</p>
      <form onSubmit={onSubmit} className="mt-7 space-y-4" noValidate>
        <FormError message={error} />
        <Field label="Full name" htmlFor="full_name" error={errs.full_name?.message}>
          <Input id="full_name" autoComplete="name" invalid={!!errs.full_name} {...form.register("full_name")} />
        </Field>
        <Field label="Email" htmlFor="email" error={errs.email?.message}>
          <Input id="email" type="email" autoComplete="email" invalid={!!errs.email} {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errs.password?.message} hint="At least 10 characters, with a letter and a number.">
          <PasswordInput id="password" autoComplete="new-password" invalid={!!errs.password} {...form.register("password")} />
        </Field>
        <Field label="Confirm password" htmlFor="confirm" error={errs.confirm?.message}>
          <PasswordInput id="confirm" autoComplete="new-password" invalid={!!errs.confirm} {...form.register("confirm")} />
        </Field>
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>
          Create account
        </Button>
        <p className="text-center text-xs text-ink-500">We only use your details to personalise this prototype. Please don&apos;t use a password you use elsewhere.</p>
      </form>
      <p className="mt-6 text-center text-sm text-ink-500">
        Already have an account?{" "}
        <Link href="/login" className="font-semibold text-brand-600 hover:underline">
          Log in
        </Link>
      </p>
    </div>
  );
}
