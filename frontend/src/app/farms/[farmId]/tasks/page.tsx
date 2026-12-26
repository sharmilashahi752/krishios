"use client";
import { useState } from "react";

import { RecordsSection } from "@/components/RecordsPage";
import { Status, Button, cx, PageHeader, Select } from "@/components/ui";
import { orAlert } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { day, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { saveOrWait } from "@/lib/offline";
import type { Member, Task } from "@/lib/types";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr, type Key } from "@/lib/i18n";

const STATUS: { value: string; label: Key }[] = [
  { value: "todo", label: "To do" },
  { value: "doing", label: "In progress" },
  { value: "done", label: "Done" },
];
const tone = { todo: "stone", doing: "blue", done: "green" } as const;

export default function TasksPage() {
  const { farm, canEdit } = useFarm();
  const { user } = useAuth();
  const { options: cycleOptions } = useCycleOptions(farm.id);
  const { data: members } = useFetch<Member[]>(canEdit ? `/organizations/${farm.organization}/members/` : null);
  const [filter, setFilter] = useState(canEdit ? "open" : "mine");
  const [version, setVersion] = useState(0);

  const query =
    filter === "mine" ? "&mine=1&open=1" : filter === "open" ? "&open=1" : filter === "done" ? "&status=done" : "";
  const isPast = (d: string | null) => !!d && d < today();

  async function setStatus(t: Task, status: string) {
    await orAlert(() => saveOrWait("PATCH", `/tasks/${t.id}/`, { status }, `${td(t.title)}: ${tr(STATUS.find((s) => s.value === status)!.label)}`));
    setVersion((v) => v + 1);
  }

  return (
    <>
      <PageHeader
        title={tr("Tasks")}
        subtitle={canEdit ? tr("Plan the work and assign it to your team.") : tr("Your work on the farm. Mark tasks as you go.")}
        actions={
          <Select aria-label={tr("Tasks")} value={filter} onChange={(e) => setFilter(e.target.value)} className="w-auto">
            <option value="open">{tr("All open tasks")}</option>
            <option value="mine">{tr("Mine and unassigned")}</option>
            <option value="done">{tr("Done")}</option>
          </Select>
        }
      />
      <RecordsSection<Task>
        key={filter + version}
        listPath={`/tasks/?farm=${farm.id}${query}`}
        apiPath="/tasks/"
        canAdd={canEdit}
        canEdit={() => canEdit}
        addLabel={tr("Add task")}
        columns={[
          {
            head: tr("Task"),
            cell: (t) => (
              <div>
                <div className="font-medium">{td(t.title)}</div>
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-500">
                  <Status tone={tone[t.status]}>{STATUS.filter((s) => s.value === t.status).map((s) => tr(s.label))}</Status>
                  <span className={cx("num", t.status !== "done" && isPast(t.due_date) && "font-medium text-red-700")}>
                    {t.due_date ? tr("Due {date}", { date: day(t.due_date) }) : tr("No due date")}
                  </span>
                  <span>{t.assigned_to_name ?? tr("Anyone")}</span>
                </div>
                {t.notes && <div className="mt-1 text-xs text-stone-500">{t.notes}</div>}
              </div>
            ),
          },
          {
            head: "",
            className: "text-right",
            cell: (t) =>
              (canEdit || t.assigned_to === null || t.assigned_to === user?.id) && (
                <div className="flex justify-end gap-1">
                  {t.status === "todo" && (
                    <Button size="sm" variant="secondary" onClick={() => setStatus(t, "doing")}>
                      {tr("Start")}
                    </Button>
                  )}
                  {t.status !== "done" ? (
                    <Button size="sm" onClick={() => setStatus(t, "done")}>
                      {tr("Done")}
                    </Button>
                  ) : (
                    <Button size="sm" variant="ghost" onClick={() => setStatus(t, "todo")}>
                      {tr("Reopen")}
                    </Button>
                  )}
                </div>
              ),
          },
        ]}
        fields={[
          { name: "title", label: tr("Task"), required: true },
          { name: "cycle", label: tr("Crop cycle"), type: "select", options: cycleOptions },
          { name: "due_date", label: tr("Due date"), type: "date" },
          { name: "assigned_to", label: tr("Assign to"), type: "select", options: (members ?? []).map((m) => ({ value: m.user.id, label: `${m.user.first_name || m.user.username} (${td(m.role)})` })) },
          { name: "status", label: tr("Status"), type: "select", required: true, options: STATUS.map((s) => ({ ...s, label: tr(s.label) })) },
          { name: "notes", label: tr("Notes"), type: "textarea" },
        ]}
        newValues={() => ({ due_date: today(), status: "todo" })}
        fromForm={(v) => ({ ...v, farm: farm.id })}
      />
    </>
  );
}
