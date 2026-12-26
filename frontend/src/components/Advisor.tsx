"use client";
// What needs attention on this farm, and a plan for the day written by the AI.
import Link from "next/link";
import { useState } from "react";

import { Icon } from "./Icon";
import { Markdown } from "./Markdown";
import { ErrorNote } from "./Billing";
import { Button, Card, cx, Loading } from "./ui";
import { orAlert, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { dateTime } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { getLang, tr } from "@/lib/i18n";
import { signalText, taskTitle, type Signal } from "@/lib/signals";
import type { Citation, Task } from "@/lib/types";

export interface AiWritten {
  content: string;
  citations: Citation[];
  created_at: string;
}
interface Advice {
  signals: Signal[];
  ai: boolean;
  brief: AiWritten | null;
}

const DOT = { red: "bg-red-500", amber: "bg-amber-500", green: "bg-brand-500", blue: "bg-sky-500" };
const SHOWN = 5;

/** A text the AI wrote, with its sources and when it was written. */
export function AiText({ text }: { text: AiWritten }) {
  const [cite, setCite] = useState<Citation | null>(null);
  return (
    <div className="rounded-2xl border border-brand-100 bg-brand-50/50 p-4 text-[0.9375rem]">
      <Markdown text={text.content} onCite={(n) => setCite(text.citations.find((c) => c.n === n) ?? null)} />
      {cite && (
        <div className="mt-3 rounded-xl border border-line bg-white px-3 py-2 text-[0.8125rem] text-stone-600">
          <div className="mb-1 font-medium text-ink">
            [{cite.n}] {cite.title}
          </div>
          “{cite.excerpt}…”
        </div>
      )}
      <p className="mt-3 text-xs text-stone-500">{tr("Written by AI from your records, {time}. It can be wrong: check before you spend money or treat a crop.", { time: dateTime(text.created_at) })}</p>
    </div>
  );
}

export function AdvisorCard({ onTaskAdded }: { onTaskAdded?: () => void }) {
  const { farm, canEdit } = useFarm();
  const base = `/farms/${farm.id}`;
  const { data, error, setData } = useFetch<Advice>(`${base}/advisor/?lang=${getLang()}`);
  const { data: tasks, reload: reloadTasks } = useFetch<Task[]>(canEdit ? `/tasks/?farm=${farm.id}&open=1` : null);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  if (error) return null; // the rest of the dashboard still works
  const rows = data?.signals ?? [];
  const brief = data?.brief;

  async function write() {
    if (!data) return;
    setBusy(true);
    setFailed(null);
    try {
      setData({ ...data, brief: await post<AiWritten>(`${base}/brief/`, { lang: getLang() }) });
    } catch (e) {
      setFailed(e);
    } finally {
      setBusy(false);
    }
  }

  async function addTask(s: Signal, title: string) {
    await orAlert(async () => {
      await post("/tasks/", { farm: farm.id, title: title.slice(0, 150), due_date: s.task?.due_date, cycle: s.task?.cycle ?? null });
      await reloadTasks();
      onTaskAdded?.();
    });
  }

  return (
    <Card
      title={tr("Farm advisor")}
      icon="sparkle"
      className="mb-4"
      actions={
        data?.ai && (
          <Button size="sm" variant={brief ? "secondary" : "primary"} icon={brief ? "refresh" : "sparkle"} disabled={busy} onClick={write}>
            {busy ? tr("Writing…") : brief ? tr("Write again") : tr("Write today's plan")}
          </Button>
        )
      }
    >
      {!data ? (
        <Loading />
      ) : (
        <div className="space-y-4">
          {failed != null && <ErrorNote error={failed} />}
          {brief && <AiText key={brief.created_at} text={brief} />}
          {rows.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("Nothing needs your attention right now.")}</p>
          ) : (
            <ul className="divide-y divide-line">
              {(all ? rows : rows.slice(0, SHOWN)).map((s, i) => {
                const title = canEdit ? taskTitle(s) : null;
                const added = tasks?.some((t) => t.title === title);
                return (
                  <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm first:pt-0 last:pb-0">
                    <span className={cx("h-2 w-2 shrink-0 rounded-full", DOT[s.level])} />
                    <Link href={base + s.link} className="min-w-0 flex-1 py-1 hover:text-brand-700">
                      {signalText(s.code, s.params)}
                    </Link>
                    {title &&
                      tasks &&
                      (added ? (
                        <span className="inline-flex items-center gap-1 text-[0.8125rem] text-stone-500">
                          <Icon name="check" className="h-3.5 w-3.5" />
                          {tr("In your tasks")}
                        </span>
                      ) : (
                        <Button size="sm" variant="secondary" icon="plus" title={title} onClick={() => addTask(s, title)}>
                          {tr("Add task")}
                        </Button>
                      ))}
                  </li>
                );
              })}
            </ul>
          )}
          {rows.length > SHOWN && (
            <button onClick={() => setAll(!all)} className="text-sm font-medium text-brand-600 hover:text-brand-700">
              {all ? tr("Show fewer") : tr("Show all {n}", { n: rows.length })}
            </button>
          )}
        </div>
      )}
    </Card>
  );
}
