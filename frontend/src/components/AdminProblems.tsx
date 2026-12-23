"use client";
import { Alert, Badge, Button, Card, Loading, Table, Td } from "./ui";
import { orAlert, post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";

interface Problem {
  id: number;
  source: "server" | "page";
  place: string;
  error: string;
  count: number;
  first_seen: string;
  last_seen: string;
}

export function AdminProblems() {
  const { data, error, reload } = useFetch<Problem[]>("/admin/problems/");
  return (
    <Card title={tr("Problems")} icon="alert">
      <p className="mb-3 text-sm text-stone-500">{tr("Errors that people ran into, without what they typed. A solved problem comes back here if it happens again.")}</p>
      {error ? (
        <Alert>{error}</Alert>
      ) : !data ? (
        <Loading />
      ) : data.length === 0 ? (
        <p className="text-sm text-stone-600">{tr("No open problems.")}</p>
      ) : (
        <Table head={[tr("Where"), tr("Error"), tr("Times"), tr("Last seen"), ""]}>
          {data.map((p) => (
            <tr key={p.id}>
              <Td>
                <span>
                  <Badge>{p.source === "server" ? tr("Server") : tr("Page")}</Badge> <span className="break-all">{p.place}</span>
                </span>
              </Td>
              <Td className="break-words">{p.error}</Td>
              <Td className="num">{p.count}</Td>
              <Td className="num">{dateTime(p.last_seen)}</Td>
              <Td>
                <Button size="sm" variant="secondary" onClick={() => orAlert(() => post(`/admin/problems/${p.id}/solved/`, {})).then(reload)}>
                  {tr("Solved")}
                </Button>
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}
