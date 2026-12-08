import Image from "next/image";
import { Clock3, Sparkles, Wallet } from "lucide-react";
import { Logo } from "@/components/layout/app-shell";

const HERO = "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=1400&q=70";

export function AuthFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden overflow-hidden bg-ink-950 lg:block">
        <Image src={HERO} alt="" fill priority sizes="50vw" className="object-cover opacity-60" />
        <div className="absolute inset-0 bg-gradient-to-t from-ink-950 via-ink-950/50 to-ink-950/10" />
        <div className="relative flex h-full flex-col justify-end p-12 text-white">
          <p className="mb-3 text-2xs font-semibold uppercase tracking-[0.2em] text-brand-300">Pilot · SRMIST Kattankulathur</p>
          <h2 className="max-w-md font-display text-4xl font-extrabold leading-tight text-white">Your campus. Your cravings. Your budget.</h2>
          <p className="mt-3 max-w-md text-white/75">One smarter food experience that knows what&apos;s open, what you like and what you can afford, right now.</p>
          <ul className="mt-8 grid max-w-lg grid-cols-3 gap-3 text-sm">
            {[
              { icon: Clock3, t: "Open now, even at 2 AM" },
              { icon: Sparkles, t: "Ask for any craving" },
              { icon: Wallet, t: "Stay inside your budget" },
            ].map((f) => (
              <li key={f.t} className="rounded-2xl bg-white/10 p-3 backdrop-blur">
                <f.icon className="mb-2 size-4 text-brand-300" aria-hidden />
                {f.t}
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="flex flex-col px-5 py-8 sm:px-10">
        <Logo />
        <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">{children}</main>
        <p className="mx-auto max-w-sm text-center text-2xs text-ink-400">
          Concept prototype, not an official Swiggy product. Uses demo restaurant data. No real orders or payments.
        </p>
      </div>
    </div>
  );
}
