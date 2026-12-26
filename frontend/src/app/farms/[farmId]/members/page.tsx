"use client";
import { useState } from "react";

import { ResetCodeModal, type ResetCodeInfo } from "@/components/ResetCode";
import { RecordForm } from "@/components/RecordForm";
import { Badge, Button, Card, Loading, Modal, PageHeader, Select, Table, Td } from "@/components/ui";
import { del, orAlert, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { useFetch } from "@/lib/hooks";
import type { Invitation, Member } from "@/lib/types";
import { dateTime, day } from "@/lib/format";
import { td, tr, type Key } from "@/lib/i18n";

interface LogEntry {
  id: number;
  action: string;
  model: string;
  summary: string;
  /** For an update: field, old value, new value. */
  changes: [string, string | null, string | null][];
  username: string | null;
  created_at: string;
}

const ROLES: { value: string; label: Key }[] = [
  { value: "owner", label: "Owner – everything, including people" },
  { value: "manager", label: "Manager – plans, records and reports" },
  { value: "worker", label: "Worker – tasks, daily log and harvests" },
];

/** A stored value as people read it: dates in their calendar, choices in their language. */
function shown(v: string | null) {
  if (v === null) return "–";
  return /^\d{4}-\d\d-\d\d$/.test(v) ? day(v) : td(v);
}

export default function MembersPage() {
  const { farm, isOwner } = useFarm();
  const { user } = useAuth();
  const org = farm.organization;
  const { data: members, reload } = useFetch<Member[]>(`/organizations/${org}/members/`);
  const { data: invited, reload: reloadInvited } = useFetch<Invitation[]>(`/organizations/${org}/invitations/`);
  const { data: log } = useFetch<LogEntry[]>(`/organizations/${org}/audit-log/`);
  const [code, setCode] = useState<ResetCodeInfo | null>(null);
  const [adding, setAdding] = useState(false);

  return (
    <>
      <PageHeader
        title={tr("People")}
        subtitle={tr("Everyone in {org}. Each person only sees what their role allows.", { org: farm.organization_name })}
        actions={isOwner && <Button onClick={() => setAdding(true)}>{tr("Add person")}</Button>}
      />
      <div className="space-y-6">
        <Card>
          {!members ? (
            <Loading />
          ) : (
            <Table head={[tr("Name"), tr("Username"), tr("Role"), ""]}>
              {members.map((m) => (
                <tr key={m.id}>
                  <Td className="font-medium">{m.user.first_name || "–"}</Td>
                  <Td>{m.user.username}</Td>
                  <Td>
                    {isOwner && m.user.id !== user?.id ? (
                      <Select
                        aria-label={tr("Role of {name}", { name: m.user.first_name || m.user.username })}
                        className="w-auto py-1"
                        value={m.role}
                        onChange={async (e) => {
                          await orAlert(() => patch(`/organizations/${org}/members/${m.id}/`, { role: e.target.value }));
                          reload();
                        }}
                      >
                        {ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {td(r.value)}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <Badge tone="green">{td(m.role)}</Badge>
                    )}
                  </Td>
                  <Td className="text-right">
                    {isOwner && m.role !== "owner" && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          if (!confirm(tr("Make a code so {user} can choose a new password?", { user: m.user.username }))) return;
                          await orAlert(async () => setCode(await post<ResetCodeInfo>(`/organizations/${org}/members/${m.id}/reset-code/`, {})));
                        }}
                      >
                        {tr("Reset password")}
                      </Button>
                    )}
                    {isOwner && m.user.id !== user?.id && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          if (!confirm(tr("Remove {user} from {org}?", { user: m.user.username, org: farm.organization_name }))) return;
                          await orAlert(() => del(`/organizations/${org}/members/${m.id}/`));
                          reload();
                        }}
                      >
                        {tr("Remove")}
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        {!!invited?.length && (
          <Card title={tr("Invited, not answered yet")}>
            <Table head={[tr("Username"), tr("Role"), ""]}>
              {invited.map((i) => (
                <tr key={i.id}>
                  <Td className="font-medium">{i.username}</Td>
                  <Td>{td(i.role)}</Td>
                  <Td className="text-right">
                    {isOwner && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          await orAlert(() => del(`/organizations/${org}/invitations/${i.id}/`));
                          reloadInvited();
                        }}
                      >
                        {tr("Cancel invitation")}
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          </Card>
        )}
        <Card title={tr("Recent changes")}>
          {!log ? (
            <Loading />
          ) : (
            <Table head={[tr("When"), tr("Who"), tr("What")]} empty={log.length === 0}>
              {log.slice(0, 30).map((l) => (
                <tr key={l.id}>
                  <Td className="num whitespace-nowrap">{dateTime(l.created_at)}</Td>
                  <Td>{l.username ?? "–"}</Td>
                  <Td>
                    <span>
                      <span className="capitalize">{td(l.action)}</span> {td(l.model.toLowerCase())}: {l.summary}
                      {l.changes.map(([field, old, now]) => (
                        <span key={field} className="block text-xs text-stone-500">
                          {td(field.replaceAll("_", " "))}: <s>{shown(old)}</s> → <span className="font-medium text-ink">{shown(now)}</span>
                        </span>
                      ))}
                    </span>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
      <ResetCodeModal info={code} onClose={() => setCode(null)} />
      <Modal open={adding} onClose={() => setAdding(false)} title={tr("Add a person")}>
        <RecordForm
          fields={[
            { name: "first_name", label: tr("Name") },
            { name: "username", label: tr("Username"), required: true, hint: tr("If this person already has a KrishiOS account, enter their username. They join when they accept your invitation.") },
            { name: "password", label: tr("First password"), hint: tr("Only needed for a new account. Share it with them in person.") },
            { name: "role", label: tr("Role"), type: "select", required: true, options: ROLES.map((r) => ({ ...r, label: tr(r.label) })) },
          ]}
          initial={{ role: "worker" }}
          onSubmit={(v) => post(`/organizations/${org}/members/`, v)}
          onDone={() => {
            setAdding(false);
            reload();
            reloadInvited();
          }}
        />
      </Modal>
    </>
  );
}
