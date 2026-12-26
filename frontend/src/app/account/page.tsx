"use client";
// Your own account: the farm businesses you belong to, and your password.
import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { MyInvitations } from "@/components/Invitations";
import { PushCard } from "@/components/PushCard";
import { RecordForm } from "@/components/RecordForm";
import { TwoStepCard } from "@/components/TwoStepCard";
import { Alert, Badge, Button, Card, Input, Label, Loading, Modal, PageHeader, Table, Td } from "@/components/ui";
import { blobUrl, del, forgetSignIn, orAlert, patch, post } from "@/lib/api";
import { useAuth, useRequireUser } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";
import type { Business } from "@/lib/types";
import { today } from "@/lib/format";
import { td, tr } from "@/lib/i18n";

export default function AccountPage() {
  const user = useRequireUser();
  const { refresh } = useAuth();
  const { data: businesses, reload } = useFetch<Business[]>(user ? "/organizations/" : null);
  const [editing, setEditing] = useState<Business | "new" | null>(null);
  const [deleting, setDeleting] = useState<Business | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [leaving, setLeaving] = useState(false);

  async function download(b: Business) {
    setBusy(b.id);
    await orAlert(async () => {
      const url = await blobUrl(`/organizations/${b.id}/export/`);
      const a = document.createElement("a");
      a.href = url;
      a.download = `krishios-${b.name}-${today()}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    });
    setBusy(null);
  }

  const changed = () => {
    setDeleting(null);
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
                      <>
                        <Button size="sm" variant="ghost" disabled={busy === b.id} onClick={() => download(b)}>
                          {busy === b.id ? tr("Preparing…") : tr("Download all records")}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditing(b)}>
                          {tr("Rename")}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setDeleting(b)}>
                          {tr("Delete")}
                        </Button>
                      </>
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
        <PushCard />
        <PasswordCard />
        <TwoStepCard />
        {!user?.is_staff && (
          <Card title={tr("Delete my account")} icon="trash">
            <p className="mb-4 max-w-2xl text-sm text-stone-600">{tr("You lose access to every farm business. What you recorded stays with the business, without your name. It cannot be undone.")}</p>
            <Button variant="secondary" onClick={() => setLeaving(true)}>
              {tr("Delete my account")}
            </Button>
          </Card>
        )}
      </div>
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("New farm business") : tr("Rename farm business")}>
        <RecordForm
          fields={[{ name: "name", label: tr("Farm business name"), required: true }]}
          initial={{ name: editing === "new" ? "" : editing?.name }}
          onSubmit={(v) => (editing === "new" ? post("/organizations/", v) : patch(`/organizations/${editing?.id}/`, v))}
          onDone={changed}
        />
      </Modal>
      <Modal open={deleting !== null} onClose={() => setDeleting(null)} title={tr("Delete {org}", { org: deleting?.name ?? "" })}>
        <div className="mb-4">
          <Alert>{tr("This deletes every farm, record, photo and document of this business, for everyone in it. It cannot be undone. Download your records first.")}</Alert>
        </div>
        <RecordForm
          fields={[{ name: "name", label: tr("Type the name of the business to delete it"), required: true, placeholder: deleting?.name }]}
          initial={{}}
          submitLabel={tr("Delete everything")}
          onSubmit={(v) => del(`/organizations/${deleting?.id}/`, v)}
          onDone={changed}
        />
      </Modal>
      <Modal open={leaving} onClose={() => setLeaving(false)} title={tr("Delete my account")}>
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            const password = new FormData(e.currentTarget).get("password");
            await orAlert(async () => {
              await del("/auth/me/", { password });
              forgetSignIn();
              location.href = "/";
            });
          }}
        >
          <Alert>{tr("You lose access to every farm business. What you recorded stays with the business, without your name. It cannot be undone.")}</Alert>
          <Label label={tr("Current password")}>
            <Input type="password" name="password" autoComplete="current-password" required />
          </Label>
          <div className="flex justify-end">
            <Button type="submit" variant="danger">
              {tr("Delete my account")}
            </Button>
          </div>
        </form>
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
