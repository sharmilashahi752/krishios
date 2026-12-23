"use client";
import { useParams, usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { AppShell, isEditorsOnly } from "@/components/AppShell";
import { Alert, Loading } from "@/components/ui";
import { useRequireUser } from "@/lib/auth";
import { FarmProvider } from "@/lib/farm";
import { useFetch } from "@/lib/hooks";
import type { Farm } from "@/lib/types";
import { tr } from "@/lib/i18n";

export default function FarmLayout({ children }: { children: ReactNode }) {
  const user = useRequireUser();
  const pathname = usePathname();
  const { farmId } = useParams<{ farmId: string }>();
  const { data: farm, error, reload } = useFetch<Farm>(user ? `/farms/${farmId}/` : null);

  return (
    <AppShell farm={farm ?? undefined}>
      {error ? (
        <div className="max-w-3xl">
          <Alert>{tr("This farm was not found, or you are not a member of it.")}</Alert>
        </div>
      ) : !farm ? (
        <Loading />
      ) : farm.my_role === "worker" && isEditorsOnly(pathname) ? (
        <div className="max-w-3xl">
          <Alert>{tr("Only the farm owner and managers can open this page.")}</Alert>
        </div>
      ) : (
        <FarmProvider farm={farm} reloadFarm={reload}>
          {children}
        </FarmProvider>
      )}
    </AppShell>
  );
}
