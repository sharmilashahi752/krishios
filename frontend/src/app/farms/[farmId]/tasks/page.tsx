"use client";
import { useState } from "react";

import { RecordsSection } from "@/components/RecordsPage";
import { Status, Button, cx, PageHeader, Select } from "@/components/ui";
import { patch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Member, Task } from "@/lib/types";
import { useCycleOptions } from "@/lib/useCycles";

const STATUS = [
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
    await patch(`/tasks/${t.id}/`, { status });
    setVersion((v) => v + 1);
  }

  return (
    <>
      <PageHeader
        title="Tasks"
        subtitle={canEdit ? "Plan the work and assign it to your team." : "Your work on the farm. Mark tasks as you go."}
        actions={
          <Select value={filter} onChange={(e) => setFilter(e.target.value)} className="w-auto">
            <option value="open">All open tasks</option>
            <option value="mine">Mine and unassigned</option>
            <option value="done">Done</option>
          </Select>
        }
      />
      <RecordsSection<Task>
        key={filter + version}
        listPath={`/tasks/?farm=${farm.id}${query}`}
        apiPath="/tasks/"
        canAdd={canEdit}
        canEdit={() => canEdit}
        addLabel="Add task"
        columns={[
          {
            head: "Task",
            cell: (t) => (
              <div>
                <div className="font-medium">{t.title}</div>
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-500">
                  <Status tone={tone[t.status]}>{STATUS.find((s) => s.value === t.status)?.label}</Status>
                  <span className={cx("num", t.status !== "done" && isPast(t.due_date) && "font-medium text-red-700")}>
                    {t.due_date ? `Due ${t.due_date}` : "No due date"}
                  </span>
                  <span>{t.assigned_to_name ?? "Anyone"}</span>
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
                      Start
                    </Button>
                  )}
                  {t.status !== "done" ? (
                    <Button size="sm" onClick={() => setStatus(t, "done")}>
                      Done
                    </Button>
                  ) : (
                    <Button size="sm" variant="ghost" onClick={() => setStatus(t, "todo")}>
                      Reopen
                    </Button>
                  )}
                </div>
              ),
          },
        ]}
        fields={[
          { name: "title", label: "Task", required: true },
          { name: "cycle", label: "Crop cycle", type: "select", options: cycleOptions },
          { name: "due_date", label: "Due date", type: "date" },
          { name: "assigned_to", label: "Assign to", type: "select", options: (members ?? []).map((m) => ({ value: m.user.id, label: `${m.user.first_name || m.user.username} (${m.role})` })) },
          { name: "status", label: "Status", type: "select", required: true, options: STATUS },
          { name: "notes", label: "Notes", type: "textarea" },
        ]}
        newValues={() => ({ due_date: today(), status: "todo" })}
        fromForm={(v) => ({ ...v, farm: farm.id })}
      />
    </>
  );
}
