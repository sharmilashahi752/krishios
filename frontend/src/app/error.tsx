"use client";
import { useEffect } from "react";

import { Button } from "@/components/ui";
import { tr } from "@/lib/i18n";
import { reportProblem } from "@/lib/problems";

export default function PageError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => reportProblem(error), [error]);
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-xl font-semibold">{tr("This page stopped working")}</h1>
      <p className="max-w-md text-sm text-stone-600">{tr("The KrishiOS team can see this problem. What you saved before is safe.")}</p>
      <div className="flex flex-wrap justify-center gap-2">
        <Button onClick={() => retry()}>{tr("Try again")}</Button>
        <Button variant="secondary" onClick={() => (location.href = "/farms")}>
          {tr("My farms")}
        </Button>
      </div>
    </main>
  );
}
