"use client";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { UsageLeft } from "@/components/Billing";
import { Icon } from "@/components/Icon";
import { Markdown } from "@/components/Markdown";
import { MicButton } from "@/components/MicButton";
import { ProposedRecord } from "@/components/ProposedRecord";
import { Button, cx, Loading } from "@/components/ui";
import { api, del, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { useFetch } from "@/lib/hooks";
import type { ChatMessage, Citation, Conversation } from "@/lib/types";
import { td, tr, type Key } from "@/lib/i18n";

interface CopilotStatus {
  gemini: boolean;
  model: string | null;
  vector_store: string;
  documents: number;
}

const SUGGESTIONS_EDITOR: Key[] = [
  "Which tasks are scheduled for tomorrow?",
  "How much have I spent on tomato so far?",
  "Which crop was most profitable last season?",
  "Can I grow potatoes with my remaining budget?",
  "Why are my tomato leaves turning yellow?",
  "How do I prevent late blight in potato?",
];
const SUGGESTIONS_WORKER: Key[] = [
  "Which tasks are scheduled for tomorrow?",
  "What are my tasks this week?",
  "Why are my tomato leaves turning yellow?",
  "How do I spray pesticide safely?",
];

function Bubble({ m, onAction }: { m: ChatMessage; onAction: (m: ChatMessage, id: number, decision: "confirm" | "reject") => void }) {
  const [cite, setCite] = useState<Citation | null>(null);
  if (m.role === "user")
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand-600 px-4 py-2.5 text-[0.9375rem] text-white shadow-[0_4px_14px_-6px_rgba(22,137,74,0.6)]">{m.content}</div>
      </div>
    );
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
        <Icon name="copilot" className="h-4 w-4" />
      </span>
      <div className="min-w-0 max-w-[85%] space-y-2">
        {m.tool_calls.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {[...new Set(m.tool_calls.map((t) => t.label))].map((l) => (
              <span key={l} className="inline-flex items-center gap-1 rounded-full border border-line bg-white px-2.5 py-0.5 text-[0.75rem] text-stone-500">
                <Icon name="check" className="h-3 w-3 text-brand-500" />
                {td(l)}
              </span>
            ))}
          </div>
        )}
        <div className="rounded-2xl rounded-tl-md border border-line bg-white px-4 py-3 text-[0.9375rem] shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <Markdown text={m.content} onCite={(n) => setCite(m.citations.find((c) => c.n === n) ?? null)} />
        </div>

        {m.actions.map((a) => (
          <ProposedRecord key={a.id} a={a} onDecide={(d) => onAction(m, a.id, d)} />
        ))}

        {m.citations.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex flex-wrap gap-1.5">
              {m.citations.map((c) => (
                <button
                  key={c.n}
                  onClick={() => setCite(cite?.n === c.n ? null : c)}
                  className={cx("inline-flex max-w-full items-center gap-1.5 rounded-lg border px-2 py-1 text-[0.75rem] transition", cite?.n === c.n ? "border-brand-300 bg-brand-50 text-brand-800" : "border-line bg-white text-stone-600 hover:border-brand-200")}
                >
                  <span className="font-semibold text-brand-700">{c.n}</span>
                  <span className="truncate">
                    {c.title}
                    {c.page ? `, ${tr("p. {n}", { n: c.page })}` : ""}
                  </span>
                </button>
              ))}
            </div>
            {cite && (
              <div className="rounded-xl border border-line bg-stone-50 px-3 py-2 text-[0.8125rem] text-stone-600">
                <div className="mb-1 font-medium text-ink">
                  [{cite.n}] {cite.title}
                </div>
                “{cite.excerpt}…”
                {cite.source && <div className="mt-1 text-[0.6875rem] text-stone-500">{cite.source}</div>}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function CopilotPage() {
  const { farm, canEdit } = useFarm();
  const { data: status } = useFetch<CopilotStatus>(`/copilot/status/?farm=${farm.id}`);
  const { data: convs, reload } = useFetch<Conversation[]>(`/conversations/?farm=${farm.id}`);
  const [active, setActive] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const justMade = useRef<number | null>(null);
  const typed = useRef(""); // what was in the box before the microphone was pressed

  useEffect(() => {
    if (active != null && active === justMade.current) {
      justMade.current = null; // its messages are already on screen; loading now would wipe the question
      return;
    }
    if (active == null) {
      setMessages([]);
      return;
    }
    let stale = false;
    (async () => {
      const c = await api<Conversation>(`/conversations/${active}/`);
      if (!stale) setMessages(c.messages ?? []);
    })();
    return () => {
      stale = true;
    };
  }, [active]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function send(q?: string) {
    const question = (q ?? text).trim();
    if (!question || busy) return;
    setBusy(true);
    setError(null);
    setText("");
    const temp: ChatMessage = { id: -Date.now(), role: "user", content: question, citations: [], tool_calls: [], actions: [], mode: "", created_at: new Date().toISOString() };
    setMessages((m) => [...m, temp]);
    try {
      let id = active;
      if (id == null) {
        id = (await post<Conversation>("/conversations/", { farm: farm.id })).id;
        justMade.current = id;
        setActive(id);
      }
      const reply = await post<ChatMessage>(`/conversations/${id}/ask/`, { message: question });
      setMessages((m) => [...m, reply]);
      reload();
    } catch (e) {
      setError((e as Error).message);
      setText(question);
      setMessages((m) => m.filter((x) => x.id !== temp.id));
    } finally {
      setBusy(false);
    }
  }

  async function onAction(m: ChatMessage, id: number, decision: "confirm" | "reject") {
    setError(null);
    try {
      const updated = await post<ChatMessage>(`/conversations/${active}/actions/${m.id}/${id}/`, { decision });
      setMessages((ms) => ms.map((x) => (x.id === m.id ? updated : x)));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    send();
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div className="flex h-[calc(100vh-6.875rem)] min-h-[32.5rem] gap-4">
      <h1 className="sr-only">{tr("Ask Copilot")}</h1>
      <aside className="hidden w-64 shrink-0 flex-col rounded-2xl border border-line bg-white p-3 shadow-[0_1px_2px_rgba(0,0,0,0.03)] lg:flex">
        <Button icon="plus" className="w-full" onClick={() => setActive(null)}>
          {tr("New chat")}
        </Button>
        <div className="mt-3 flex-1 space-y-0.5 overflow-y-auto">
          {!convs ? (
            <Loading />
          ) : convs.length === 0 ? (
            <p className="px-2 py-4 text-center text-sm text-stone-500">{tr("No chats yet")}</p>
          ) : (
            convs.map((c) => (
              <div key={c.id} className={cx("group flex items-center rounded-xl", active === c.id ? "bg-brand-50" : "hover:bg-stone-50")}>
                <button onClick={() => setActive(c.id)} className={cx("min-w-0 flex-1 truncate px-3 py-2 text-left text-sm", active === c.id ? "font-medium text-brand-800" : "text-stone-700")}>
                  {c.title || tr("New chat")}
                </button>
                <button
                  onClick={async () => {
                    if (!confirm(tr("Delete this chat?"))) return;
                    await del(`/conversations/${c.id}/`);
                    if (active === c.id) setActive(null);
                    reload();
                  }}
                  className="mr-1 hidden rounded-lg p-1.5 text-stone-500 hover:bg-white hover:text-red-500 group-hover:block"
                  aria-label={tr("Delete chat")}
                >
                  <Icon name="trash" className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
        {status && (
          <div className="mt-2 space-y-1 border-t border-line px-2 pt-3 text-[0.75rem] text-stone-500">
            <div className="flex items-center gap-1.5">
              <span className={cx("h-2 w-2 rounded-full", status.gemini ? "bg-brand-500" : "bg-amber-400")} />
              {status.gemini ? status.model : tr("Offline mode (no Gemini key)")}
            </div>
            <div>{tr("{n} documents", { n: status.documents })} · {status.vector_store}</div>
          </div>
        )}
      </aside>

      <section className="flex min-w-0 flex-1 flex-col rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
        <div className="flex items-center justify-between border-b border-line px-5 py-3">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <Icon name="copilot" className="h-4 w-4" />
            </span>
            <div>
              <div className="text-[0.9375rem] font-semibold">{tr("Krishi Copilot")}</div>
              <div className="text-xs text-stone-500">{tr("Answers from your farm records and agricultural guides")}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 lg:hidden">
            {convs && convs.length > 0 && (
              <select
                aria-label={tr("Earlier chats")}
                value={active ?? ""}
                disabled={busy}
                onChange={(e) => setActive(e.target.value ? Number(e.target.value) : null)}
                className="h-9 w-28 rounded-full border border-stone-200 bg-white px-3 text-sm sm:w-48"
              >
                <option value="">{tr("Earlier chats")}</option>
                {convs.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title || tr("New chat")}
                  </option>
                ))}
              </select>
            )}
            <Button size="sm" variant="secondary" icon="plus" className="lg:hidden" onClick={() => setActive(null)}>
              {tr("New")}
            </Button>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:px-6">
          {messages.length === 0 && !busy ? (
            <div className="mx-auto flex max-w-xl flex-col items-center pt-6 text-center">
              <span className="mb-3 inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-400 to-brand-600 text-white shadow-[0_10px_30px_-10px_rgba(22,137,74,0.6)]">
                <Icon name="sparkle" className="h-7 w-7" />
              </span>
              <h2 className="text-xl font-semibold">{tr("How can I help on {farm}?", { farm: farm.name })}</h2>
              <p className="mt-1 text-sm text-stone-500">{canEdit ? tr("Ask about your tasks, spending, crops, stock or any farming problem. I show where each answer comes from.") : tr("Ask about your tasks, crops, stock or any farming problem. I show where each answer comes from.")}</p>
              <p className="mt-2 text-sm text-stone-500">{canEdit ? tr("You can also tell me what happened, for example “Sold 40 kg of tomato to Ram at Rs 60”. I fill in the record and you confirm it.") : tr("You can also tell me what happened, for example “Picked 50 kg of tomato today” or “Weeded the potato for 3 hours”. I fill in the record and you confirm it.")}</p>
              <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
                {(canEdit ? SUGGESTIONS_EDITOR : SUGGESTIONS_WORKER).map((s) => (
                  <button key={s} onClick={() => send(tr(s))} className="rounded-xl border border-line bg-white px-4 py-3 text-left text-sm text-stone-700 transition hover:border-brand-300 hover:bg-brand-50/40">
                    {tr(s)}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => <Bubble key={m.id} m={m} onAction={onAction} />)
          )}
          {busy && (
            <div className="flex items-center gap-3 text-sm text-stone-500">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                <Icon name="copilot" className="h-4 w-4" />
              </span>
              <span className="flex gap-1">
                <span className="h-2 w-2 animate-bounce rounded-full bg-brand-400 [animation-delay:-0.3s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-brand-400 [animation-delay:-0.15s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-brand-400" />
              </span>
              {tr("Looking at your farm records…")}
            </div>
          )}
          <div ref={end} />
        </div>

        <form onSubmit={submit} className="border-t border-line p-3 sm:p-4">
          {error && <p className="mb-2 text-sm text-red-700">{error}</p>}
          <div className="flex items-end gap-2 rounded-2xl border border-stone-200 bg-white p-2 transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-100">
            <textarea
              aria-label={tr("Your question")}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKey}
              rows={1}
              placeholder={tr("Ask in English or नेपाली…")}
              className="max-h-40 min-h-[2.5rem] flex-1 resize-none bg-transparent px-2 py-2 text-[0.9375rem] outline-none placeholder:text-stone-400"
            />
            <MicButton
              disabled={busy}
              onStart={() => {
                typed.current = text.trim();
                setError(null);
              }}
              onText={(heard) => setText([typed.current, heard].filter(Boolean).join(" "))}
              onError={setError}
            />
            <Button type="submit" icon="send" disabled={busy || !text.trim()} aria-label={tr("Send")}>
              {tr("Send")}
            </Button>
          </div>
          {status?.gemini && (
            <div className="mt-1.5 px-1">
              <UsageLeft org={farm.organization} kind="ai_questions" refresh={messages.length} />
            </div>
          )}
          <p className="mt-1.5 px-1 text-[0.6875rem] text-stone-500">{tr("Copilot can be wrong. Check important advice with an agriculture technician. Nothing is changed in your records unless you press Confirm.")}</p>
        </form>
      </section>
    </div>
  );
}
