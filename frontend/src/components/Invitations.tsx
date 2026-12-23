"use client";
// Invitations to join other farm businesses, shown until the person answers.
import { useState } from "react";

import { Alert, Button, Card, TextLink } from "./ui";
import { api, orAlert } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";
import type { Invitation } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

export function MyInvitations({ onJoined }: { onJoined?: () => void }) {
  const { user, refresh } = useAuth();
  const { data, reload } = useFetch<Invitation[]>(user ? "/invitations/" : null);
  const [busy, setBusy] = useState(false);
  if (!data?.length) return null;

  async function answer(inv: Invitation, what: "accept" | "decline") {
    setBusy(true);
    await orAlert(async () => {
      await api(`/invitations/${inv.id}/${what}/`, { method: "POST", body: {} });
      if (what === "accept") {
        await refresh();
        onJoined?.();
      }
    });
    await reload();
    setBusy(false);
  }

  return (
    <Card title={tr("Invitations")} icon="people" className="mb-6">
      {user?.needs_own_password && (
        <div className="mb-3">
          <Alert tone="amber">
            {tr("Your farm owner chose your password. Choose your own before you join another business.")} <TextLink href="/account">{tr("Change password")}</TextLink>
          </Alert>
        </div>
      )}
      <ul className="divide-y divide-line">
        {data.map((i) => (
          <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
            <div className="min-w-0 text-sm">
              <div className="font-medium">{i.organization_name}</div>
              <div className="text-stone-500">
                {i.invited_by_name ? tr("{name} invites you to join as {role}", { name: i.invited_by_name, role: td(i.role) }) : tr("You are invited to join as {role}", { role: td(i.role) })}
              </div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => answer(i, "decline")}>
                {tr("Decline")}
              </Button>
              <Button size="sm" disabled={busy || user?.needs_own_password} onClick={() => answer(i, "accept")}>
                {tr("Join")}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
