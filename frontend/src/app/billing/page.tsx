"use client";
// "Plan and usage" without naming a business: go straight there when there is only one.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { AppShell } from "@/components/AppShell";
import { Icon } from "@/components/Icon";
import { Alert, Loading, PageHeader } from "@/components/ui";
import { useRequireUser } from "@/lib/auth";
import { tr } from "@/lib/i18n";

export default function BillingHome() {
  const user = useRequireUser();
  const router = useRouter();
  const mine = user?.memberships?.filter((m) => m.role !== "worker");
  const only = mine?.length === 1 ? mine[0].organization : null;
  useEffect(() => {
    if (only) router.replace(`/billing/${only}`);
  }, [only, router]);

  return (
    <AppShell>
      {!mine || only ? (
        <Loading />
      ) : (
        <>
          <PageHeader title={tr("Plan and usage")} subtitle={tr("Each farm business has its own plan.")} />
          {mine.length === 0 && <Alert tone="blue">{tr("Ask your farm owner about the plan.")}</Alert>}
          <ul className="space-y-3">
            {mine.map((m) => (
              <li key={m.id}>
                <Link href={`/billing/${m.organization}`} className="flex items-center justify-between rounded-2xl border border-line bg-white p-5 font-medium hover:border-brand-300">
                  {m.organization_name}
                  <Icon name="chevronLeft" className="h-4 w-4 rotate-180 text-stone-500" />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </AppShell>
  );
}
