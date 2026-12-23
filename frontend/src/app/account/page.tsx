"use client";
// Your own account: the farm businesses you belong to, and your password.
import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { MyInvitations } from "@/components/Invitations";
import { RecordForm } from "@/components/RecordForm";
import { Alert, Badge, Button, Card, Input, Label, Loading, Modal, PageHeader, Table, Td } from "@/components/ui";
import { orAlert, patch, post } from "@/lib/api";
import { useAuth, useRequireUser } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";
import type { Business } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

export default function AccountPage() {
  const user = useRequireUser();
  const { refresh } = useAuth();
  const { data: businesses, reload } = useFetch<Business[]>(user ? "/organizations/" : null);
  const [editing, setEditing] = useState<Business | "new" | null>(null);
  const changed = () => {
    setEditing(null);
    void reload();
    void refresh();
  };

  return (
    <AppShell>
      <PageHeader title={tr("My account")} subtitle={tr("The farm businesses you belong to, and your password.")} />
      <MyInvitations onJoined={reload} />
      <div className="space-y-6">
        <Card title={tr("My farm businesses")} icon="farms" actions={<Button size="sm" icon="plus" onClick={() => setEditing("new")}>{tr("New farm business")}</Button>}>
          <p className="mb-4 text-sm text-stone-500">{tr("Each business is separate: its people, farms, money and documents are never shown to another business.")}</p>
          {!businesses ? (
            <Loading />
          ) : (
            <Table head={[tr("Farm business"), tr("Your role"), tr("Farms"), tr("Members"), ""]} empty={businesses.length === 0}>
              {businesses.map((b) => (
                <tr key={b.id}>
                  <Td className="font-medium">{b.name}</Td>
                  <Td>
                    <Badge tone="green">{td(b.my_role)}</Badge>
                  </Td>
                  <Td className="num">{b.farms}</Td>
                  <Td className="num">{b.members}</Td>
                  <Td className="whitespace-nowrap text-right">
                    {b.my_role === "owner" && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(b)}>
                        {tr("Rename")}
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        if (!confirm(tr("Leave {org}? You will no longer see its farms.", { org: b.name }))) return;
                        await orAlert(() => post(`/organizations/${b.id}/leave/`, {}));
                        changed();
                      }}
                    >
                      {tr("Leave")}
                    </Button>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        <PasswordCard />
      </div>
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("New farm business") : tr("Rename farm business")}>
        <RecordForm
          fields={[{ name: "name", label: tr("Farm business name"), required: true }]}
          initial={{ name: editing === "new" ? "" : editing?.name }}
          onSubmit={(v) => (editing === "new" ? post("/organizations/", v) : patch(`/organizations/${editing?.id}/`, v))}
          onDone={changed}
        />
      </Modal>
    </AppShell>
  );
}

function PasswordCard() {
  const { user, changePassword } = useAuth();
  const [form, setForm] = useState({ current: "", next: "", again: "" });
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const field = (k: keyof typeof form) => ({ type: "password", required: true, value: form[k], onChange: (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value }) });

  return (
    <Card title={tr("Change password")} icon="shield">
      <form
        className="max-w-sm space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          setDone(false);
          if (form.next !== form.again) return setError(tr("The two new passwords are not the same."));
          setBusy(true);
          setError(null);
          try {
            await changePassword(form.current, form.next);
            setForm({ current: "", next: "", again: "" });
            setDone(true);
          } catch (err) {
            setError((err as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {user?.needs_own_password && <Alert tone="amber">{tr("Your farm owner chose your password. Change it so that only you know it.")}</Alert>}
        <Label label={tr("Current password")}>
          <Input {...field("current")} autoComplete="current-password" />
        </Label>
        <Label label={tr("New password")} hint={tr("At least 8 characters, not only numbers.")}>
          <Input {...field("next")} autoComplete="new-password" />
        </Label>
        <Label label={tr("New password again")}>
          <Input {...field("again")} autoComplete="new-password" />
        </Label>
        {error && <Alert>{error}</Alert>}
        {done && <Alert tone="green">{tr("Password changed. Other devices are signed out.")}</Alert>}
        <Button type="submit" disabled={busy}>
          {busy ? tr("Saving…") : tr("Change password")}
        </Button>
      </form>
    </Card>
  );
}
