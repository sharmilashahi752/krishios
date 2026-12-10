"use client";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { Badge, Button, Card, Loading, Modal, PageHeader, Select, Table, Td } from "@/components/ui";
import { del, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { useFetch } from "@/lib/hooks";
import type { Member } from "@/lib/types";

interface LogEntry {
  id: number;
  action: string;
  model: string;
  summary: string;
  username: string | null;
  created_at: string;
}

const ROLES = [
  { value: "owner", label: "Owner – everything, including people" },
  { value: "manager", label: "Manager – plans, records and reports" },
  { value: "worker", label: "Worker – tasks, daily log and harvests" },
];

export default function MembersPage() {
  const { farm, isOwner } = useFarm();
  const { user } = useAuth();
  const org = farm.organization;
  const { data: members, reload } = useFetch<Member[]>(`/organizations/${org}/members/`);
  const { data: log } = useFetch<LogEntry[]>(`/organizations/${org}/audit-log/`);
  const [adding, setAdding] = useState(false);

  return (
    <>
      <PageHeader
        title="People"
        subtitle={`Everyone in ${farm.organization_name}. Each person only sees what their role allows.`}
        actions={isOwner && <Button onClick={() => setAdding(true)}>Add person</Button>}
      />
      <div className="space-y-6">
        <Card>
          {!members ? (
            <Loading />
          ) : (
            <Table head={["Name", "Username", "Role", ""]}>
              {members.map((m) => (
                <tr key={m.id}>
                  <Td className="font-medium">{m.user.first_name || "–"}</Td>
                  <Td>{m.user.username}</Td>
                  <Td>
                    {isOwner && m.user.id !== user?.id ? (
                      <Select
                        className="w-auto py-1"
                        value={m.role}
                        onChange={async (e) => {
                          await patch(`/organizations/${org}/members/${m.id}/`, { role: e.target.value });
                          reload();
                        }}
                      >
                        {ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.value}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <Badge tone="green">{m.role}</Badge>
                    )}
                  </Td>
                  <Td className="text-right">
                    {isOwner && m.user.id !== user?.id && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          if (!confirm(`Remove ${m.user.username} from ${farm.organization_name}?`)) return;
                          await del(`/organizations/${org}/members/${m.id}/`);
                          reload();
                        }}
                      >
                        Remove
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        <Card title="Recent changes">
          {!log ? (
            <Loading />
          ) : (
            <Table head={["When", "Who", "What"]} empty={log.length === 0}>
              {log.slice(0, 30).map((l) => (
                <tr key={l.id}>
                  <Td className="num whitespace-nowrap">{new Date(l.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</Td>
                  <Td>{l.username ?? "–"}</Td>
                  <Td>
                    <span className="capitalize">{l.action}</span> {l.model.toLowerCase()}: {l.summary}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
      <Modal open={adding} onClose={() => setAdding(false)} title="Add a person">
        <RecordForm
          fields={[
            { name: "first_name", label: "Name" },
            { name: "username", label: "Username", required: true, hint: "If this person already has a KrishiOS account, enter their username." },
            { name: "password", label: "First password", hint: "Only needed for a new account. Share it with them in person." },
            { name: "role", label: "Role", type: "select", required: true, options: ROLES },
          ]}
          initial={{ role: "worker" }}
          onSubmit={(v) => post(`/organizations/${org}/members/`, v)}
          onDone={() => {
            setAdding(false);
            reload();
          }}
        />
      </Modal>
    </>
  );
}
