"use client";
// Opened by a buyer from the QR code on a crate; no sign-in. With ?label=1 it is the label itself.
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { BuyerPageView, place, QrCode, type BuyerPageData } from "@/components/BuyerPage";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { Alert, Button, Loading } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { day } from "@/lib/format";
import { td, tr } from "@/lib/i18n";

function Harvest() {
  const { token } = useParams<{ token: string }>();
  const label = useSearchParams().has("label");
  const [data, setData] = useState<BuyerPageData | "missing" | "failed" | null>(null);
  useEffect(() => {
    fetch(`${API_URL}/public/harvests/${encodeURIComponent(token)}/`)
      .then(async (r) => setData(r.ok ? await r.json() : r.status === 404 ? "missing" : "failed"))
      .catch(() => setData("failed"));
  }, [token]);

  if (!data) return <Loading />;
  if (data === "missing") return <Alert tone="amber">{tr("This page does not exist any more. Ask the seller.")}</Alert>;
  if (data === "failed") return <Alert>{tr("The page could not be loaded. Check your internet and try again.")}</Alert>;
  if (!label) return <BuyerPageView p={data} />;
  return (
    <>
      <div className="mb-5 print:hidden">
        <Button onClick={() => window.print()}>{tr("Print label")}</Button>
      </div>
      <div className="flex w-[9cm] items-center gap-3 border border-stone-300 p-3">
        <QrCode text={`${location.origin}/h/${token}`} className="h-[3.2cm] w-[3.2cm] shrink-0" />
        <div className="min-w-0 text-sm">
          <p className="text-lg font-semibold">{td(data.crop)}</p>
          <p>{data.farm}</p>
          <p>{place(data)}</p>
          <p>{tr("Picked on")} {day(data.harvested)}</p>
        </div>
      </div>
    </>
  );
}

export default function HarvestForBuyers() {
  return (
    <div className="flex-1 bg-white">
      <header className="mx-auto flex h-16 max-w-md items-center justify-between px-4 print:hidden">
        <Link href="/">
          <Logo />
        </Link>
        <LanguageSwitch />
      </header>
      <main className="mx-auto max-w-md px-4 pb-16 pt-4">
        <Suspense>
          <Harvest />
        </Suspense>
      </main>
    </div>
  );
}
