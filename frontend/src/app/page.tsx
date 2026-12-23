"use client";
// Public home page: what KrishiOS does and what it costs. Signed-in people go to their farms.
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { TierCards } from "@/components/Billing";
import { Icon, type IconName } from "@/components/Icon";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { Button, cx, Segmented } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import type { Tier } from "@/lib/billing";
import { useFetch } from "@/lib/hooks";
import { td, tr, type Key } from "@/lib/i18n";

const FEATURES: { icon: IconName; title: Key; text: Key }[] = [
  { icon: "decide", title: "Know what to plant", text: "Three plans for your land, water, labour and budget, from more profit to less risk, with the chance of a loss for each." },
  { icon: "sparkle", title: "A plan for today", text: "The advisor reads your crops, stock, loans, the weather and Kalimati prices, and tells you what needs doing first." },
  { icon: "camera", title: "Check a sick leaf", text: "Take a photo of a tomato, potato, cucumber, cabbage or cauliflower leaf. It says so when it is not sure." },
  { icon: "copilot", title: "Ask in Nepali or English", text: "Copilot answers from your own records and farming guides, and shows where each answer comes from." },
  { icon: "finance", title: "See your real profit", text: "Expenses, sales, loans and what buyers still owe you, for each crop and season." },
  { icon: "people", title: "Work as a team", text: "Give tasks to managers and workers. Workers never see your money." },
];

const STEPS: { title: Key; text: Key }[] = [
  { title: "Add your farm", text: "Your district, fields and irrigation. It takes a few minutes." },
  { title: "Choose a crop plan", text: "KrishiOS turns the plan you approve into crop cycles and tasks." },
  { title: "Follow it day by day", text: "Get warnings before frost, rain and disease, and see what each crop earned." },
];

export default function Home() {
  const { user } = useAuth();
  const router = useRouter();
  const { data: list } = useFetch<{ trial_days: number; trial_tier: string; tiers: Tier[] }>("/billing/tiers/");
  const [period, setPeriod] = useState<"month" | "year">("month");
  useEffect(() => {
    if (user) router.replace("/farms");
  }, [user, router]);
  const trial = list?.tiers.find((t) => t.code === list.trial_tier);
  const start = (
    <Link href="/register">
      <Button className="h-12 px-6 text-[0.9375rem] sm:h-12">{tr("Start for free")}</Button>
    </Link>
  );

  return (
    <div className="flex-1 bg-white">
      <header className="sticky top-0 z-30 border-b border-line bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-3 sm:px-6">
          <Logo />
          <a href="#prices" className="ml-6 hidden text-sm font-medium text-stone-600 hover:text-ink sm:block">
            {tr("Prices")}
          </a>
          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            <LanguageSwitch />
            <Link href="/login" className="whitespace-nowrap rounded-full px-2 py-2 text-sm font-medium hover:text-brand-700 sm:px-3">
              {tr("Sign in")}
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-6xl px-4 pb-14 pt-12 sm:px-6 sm:pt-20">
          <div className="max-w-3xl">
            <h1 className="text-[2.25rem] font-semibold leading-tight tracking-tight sm:text-[3.25rem]">{tr("Run your vegetable farm with a plan, not a guess")}</h1>
            <p className="mt-5 text-lg text-stone-600">{tr("KrishiOS helps Nepali vegetable farms choose crops, spot disease early, follow the weather and the market, and know their real profit.")}</p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              {start}
              {list && trial && <p className="text-sm text-stone-500">{tr("{n} days of the {tier} plan free. No payment needed.", { n: list.trial_days, tier: td(trial.name) })}</p>}
            </div>
          </div>
          <Image src="/dashboard.png" alt={tr("The KrishiOS dashboard of a demo farm")} width={2560} height={1500} priority className="mt-12 h-auto w-full rounded-2xl border border-line shadow-[0_30px_80px_-40px_rgba(0,0,0,0.35)]" />
        </section>

        <section className="bg-canvas py-16">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <h2 className="text-[1.75rem] font-semibold tracking-tight">{tr("Everything from seed to sale")}</h2>
            <div className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((f) => (
                <div key={f.title}>
                  <Icon name={f.icon} className="h-6 w-6 text-brand-600" />
                  <h3 className="mt-3 text-[1.0625rem] font-semibold">{tr(f.title)}</h3>
                  <p className="mt-1.5 text-[0.9375rem] text-stone-600">{tr(f.text)}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="text-[1.75rem] font-semibold tracking-tight">{tr("How to start")}</h2>
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <li key={s.title} className="border-t-2 border-brand-500 pt-4">
                <span className="num text-sm font-semibold text-brand-700">{i + 1}</span>
                <h3 className="mt-1 text-[1.0625rem] font-semibold">{tr(s.title)}</h3>
                <p className="mt-1.5 text-[0.9375rem] text-stone-600">{tr(s.text)}</p>
              </li>
            ))}
          </ol>
        </section>

        {list && (
          <section id="prices" className="scroll-mt-16 bg-canvas py-16">
            <div className="mx-auto max-w-6xl px-4 sm:px-6">
              <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h2 className="text-[1.75rem] font-semibold tracking-tight">{tr("Prices")}</h2>
                  <p className="mt-2 text-[0.9375rem] text-stone-600">{tr("The Free plan never ends. If a paid plan ends, you keep all your records.")}</p>
                </div>
                <Segmented value={period} onChange={setPeriod} options={[{ value: "month", label: tr("Monthly") }, { value: "year", label: tr("Yearly") }]} />
              </div>
              <TierCards
                tiers={list.tiers}
                period={period}
                action={(t) => (
                  <Link href="/register">
                    <Button variant={t.code === list.trial_tier ? "primary" : "secondary"} className="w-full">
                      {t.code === list.trial_tier ? tr("Try free for {n} days", { n: list.trial_days }) : tr("Create an account")}
                    </Button>
                  </Link>
                )}
              />
            </div>
          </section>
        )}

        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <div className={cx("flex flex-wrap items-center justify-between gap-6 rounded-3xl bg-brand-50 p-8 sm:p-10")}>
            <div className="max-w-xl">
              <h2 className="text-[1.5rem] font-semibold tracking-tight">{tr("Your records stay yours")}</h2>
              <p className="mt-2 text-[0.9375rem] text-stone-600">{tr("Each farm business is separate. Nobody outside yours can see your fields, money or documents, and you can download your records.")}</p>
            </div>
            {start}
          </div>
        </section>
      </main>
      <footer className="border-t border-line py-8 px-4 text-center text-sm text-stone-500">
        {tr("KrishiOS. AI advice can be wrong: check with an agriculture technician before you treat a crop.")}{" "}
        <Link href="/privacy" className="whitespace-nowrap underline">
          {tr("Privacy")}
        </Link>
      </footer>
    </div>
  );
}
