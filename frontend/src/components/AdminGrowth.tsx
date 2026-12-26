"use client";
// Platform admin: how KrishiOS itself is doing. Counts only, nothing from a farm's records.
import { Alert, Card, Loading, Stat, Table, Td } from "./ui";
import { day, monthLabel, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";

interface Growth {
  months: { month: string; joined: number; of_them_paid: number; received_npr: number }[];
  trials_over: number;
  trials_paid: number;
  quiet_days: number;
  active: number;
  quiet: { id: number; name: string; ends_on: string }[];
  ai_questions: number;
  leaf_photos: number;
}

export function AdminGrowth() {
  const { data: d, error } = useFetch<Growth>("/admin/growth/");
  if (error) return <Alert>{error}</Alert>;
  if (!d) return <Loading />;
  return (
    <Card title={tr("How KrishiOS is growing")} icon="analytics">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat
          icon="wallet"
          label={tr("Paid after the free trial")}
          value={d.trials_over ? `${num((d.trials_paid / d.trials_over) * 100)}%` : "–"}
          sub={tr("{a} of {b} businesses", { a: num(d.trials_paid), b: num(d.trials_over) })}
        />
        <Stat icon="people" label={tr("Active businesses")} value={num(d.active)} sub={tr("Wrote something in the last {n} days", { n: d.quiet_days })} />
        <Stat icon="copilot" label={tr("AI questions this month")} value={num(d.ai_questions)} />
        <Stat icon="camera" label={tr("Leaf photos this month")} value={num(d.leaf_photos)} />
      </div>
      {d.quiet.length > 0 && (
        <div className="mt-4">
          <Alert tone="amber">
            {tr("These businesses pay but wrote nothing in the last {n} days. Ask them if they need help before their plan ends:", { n: d.quiet_days })}{" "}
            {d.quiet.map((q) => `${q.name} (${day(q.ends_on)})`).join(", ")}
          </Alert>
        </div>
      )}
      <div className="mt-4">
        <Table stack={false} head={[tr("Month"), tr("Joined"), tr("Paid later"), tr("Received")]}>
          {d.months.map((m) => (
            <tr key={m.month}>
              <Td className="num whitespace-nowrap">{monthLabel(m.month.slice(0, 7))}</Td>
              <Td className="num">{num(m.joined)}</Td>
              <Td className="num">{num(m.of_them_paid)}</Td>
              <Td className="num">{npr(m.received_npr)}</Td>
            </tr>
          ))}
        </Table>
      </div>
      <p className="mt-3 text-xs text-stone-500">{tr("“Paid later” counts the businesses that joined in that month and have paid at least once since. Deleted businesses are not in the counts, but the money they paid is.")}</p>
    </Card>
  );
}
