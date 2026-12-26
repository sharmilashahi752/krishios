"use client";
// Upload, list and search knowledge documents. Used by the farm knowledge
// base (organization documents) and the platform admin (shared documents).
import { useState } from "react";

import { ErrorNote } from "./Billing";
import { Icon } from "./Icon";
import { Alert, Badge, Button, Card, Input, Label, Loading, Modal, Segmented, Status, Table, Td, Textarea } from "./ui";
import { api, del, post, upload } from "@/lib/api";
import { useFetch } from "@/lib/hooks";
import type { KnowledgeDoc } from "@/lib/types";
import { shortDate } from "@/lib/format";
import { td, tr } from "@/lib/i18n";

export function KnowledgeManager({ organization, canManageShared, searchFarm }: { organization: number | null; canManageShared: boolean; searchFarm?: number }) {
  const [scope, setScope] = useState<"all" | "mine" | "shared">(organization ? "all" : "shared");
  const { data: docs, reload } = useFetch<KnowledgeDoc[]>(`/knowledge/?scope=${scope}${organization ? `&organization=${organization}` : ""}`);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"file" | "text">("file");
  const [title, setTitle] = useState("");
  const [source, setSource] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [chunks, setChunks] = useState<{ doc: KnowledgeDoc; items: { index: number; page: number | null; text: string }[] } | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<{ title: string; page: number | null; text: string; shared: boolean }[] | null>(null);

  const canDelete = (d: KnowledgeDoc) => (d.shared ? canManageShared : organization != null && d.organization === organization);

  async function save() {
    setBusy(true);
    setError(null);
    const form = new FormData();
    if (organization) form.append("organization", String(organization));
    form.append("title", title || file?.name.replace(/\.[^.]+$/, "") || "Untitled");
    form.append("source", source);
    if (mode === "file" && file) form.append("file", file);
    else form.append("text", text);
    try {
      await upload("/knowledge/", form);
      setOpen(false);
      setTitle("");
      setSource("");
      setFile(null);
      setText("");
      reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      {searchFarm && (
        <Card title={tr("Test a search")} icon="search">
          <form
            className="flex gap-2"
            onSubmit={async (e) => {
              e.preventDefault();
              if (q.trim()) setHits(await api(`/copilot/search/?farm=${searchFarm}&q=${encodeURIComponent(q)}`));
            }}
          >
            <Input aria-label={tr("Search")} value={q} onChange={(e) => setQ(e.target.value)} placeholder={tr("e.g. late blight in potato")} />
            <Button type="submit" icon="search">
              {tr("Search")}
            </Button>
          </form>
          {hits && (
            <ul className="mt-4 space-y-2">
              {hits.length === 0 && <li className="text-sm text-stone-500">{tr("No matching passages.")}</li>}
              {hits.map((h, i) => (
                <li key={i} className="rounded-xl border border-line p-3 text-sm">
                  <div className="mb-1 flex items-center gap-2 font-medium">
                    {i + 1}. {h.title}
                    {h.page && <span className="text-stone-500">{tr("p. {n}", { n: h.page })}</span>}
                    {h.shared ? <Badge>{tr("shared")}</Badge> : <Badge tone="green">{tr("yours")}</Badge>}
                  </div>
                  <p className="line-clamp-3 text-stone-600">{h.text}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <Card
        title={tr("Documents")}
        icon="book"
        actions={
          <>
            {organization && (
              <Segmented
                value={scope}
                onChange={setScope}
                options={[
                  { value: "all", label: tr("All") },
                  { value: "mine", label: tr("Ours") },
                  { value: "shared", label: tr("Shared") },
                ]}
              />
            )}
            <Button size="sm" icon="upload" onClick={() => setOpen(true)}>
              {tr("Add document")}
            </Button>
          </>
        }
      >
        {!docs ? (
          <Loading />
        ) : (
          <Table head={[tr("Title"), tr("Visibility"), tr("Status"), tr("Passages"), tr("Added"), ""]} empty={docs.length === 0}>
            {docs.map((d) => (
              <tr key={d.id}>
                <Td className="font-medium">
                  {d.title}
                  {d.source && <div className="max-w-md truncate text-xs font-normal text-stone-500">{d.source}</div>}
                </Td>
                <Td>{d.shared ? <Badge>{tr("Shared with all farms")}</Badge> : <Badge tone="green">{tr("Private to your business")}</Badge>}</Td>
                <Td>
                  <Status tone={d.status === "ready" ? "green" : d.status === "failed" ? "red" : "amber"}>{td(d.status)}</Status>
                  {d.error && <div className="text-xs text-red-700">{td(d.error)}</div>}
                  {d.status === "ready" && <div className="text-xs text-stone-500">{d.embedded ? tr("vector + keyword search") : tr("keyword search only")}</div>}
                </Td>
                <Td className="num">{d.chunk_count}</Td>
                <Td className="whitespace-nowrap text-stone-500">
                  {shortDate(d.created_at)}
                  {d.uploaded_by_name && ` · ${d.uploaded_by_name}`}
                </Td>
                <Td className="whitespace-nowrap text-right">
                  <Button size="sm" variant="ghost" onClick={async () => setChunks({ doc: d, items: await api(`/knowledge/${d.id}/chunks/`) })}>
                    {tr("View")}
                  </Button>
                  {canDelete(d) && (
                    <>
                      <Button
                        size="sm"
                        variant="ghost"
                        title={tr("Rebuild embeddings")}
                        onClick={async () => {
                          await post(`/knowledge/${d.id}/reindex/`, {});
                          reload();
                        }}
                      >
                        <Icon name="refresh" className="h-4 w-4" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          if (!confirm(tr("Delete “{title}”?", { title: d.title }))) return;
                          await del(`/knowledge/${d.id}/`);
                          reload();
                        }}
                      >
                        <Icon name="trash" className="h-4 w-4" />
                      </Button>
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title={organization ? tr("Add a private document") : tr("Add a shared document")}>
        <div className="space-y-3">
          <Segmented
            value={mode}
            onChange={setMode}
            options={[
              { value: "file", label: tr("Upload file") },
              { value: "text", label: tr("Paste text") },
            ]}
          />
          <Label label={tr("Title")}>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={tr("e.g. Tomato production manual")} />
          </Label>
          <Label label={tr("Source (optional)")} hint={tr("Publisher, author and year, shown next to citations.")}>
            <Input value={source} onChange={(e) => setSource(e.target.value)} placeholder={tr("e.g. NARC, 2024")} />
          </Label>
          {mode === "file" ? (
            <Label label={tr("File")} hint={tr("PDF with selectable text, .txt or .md, up to 20 MB.")}>
              <Input type="file" accept=".pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </Label>
          ) : (
            <Label label={tr("Text")}>
              <Textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} placeholder={tr("Paste notes, buyer terms, a recommendation from your technician…")} />
            </Label>
          )}
          {error != null && <ErrorNote error={error} />}
          <div className="flex justify-end">
            <Button onClick={save} disabled={busy || (mode === "file" ? !file : !text.trim())}>
              {busy ? tr("Reading and indexing…") : tr("Add document")}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={chunks !== null} onClose={() => setChunks(null)} title={chunks?.doc.title ?? ""} wide>
        <div className="max-h-[60vh] space-y-2 overflow-y-auto">
          {chunks?.items.map((c) => (
            <div key={c.index} className="rounded-xl border border-line p-3 text-sm text-stone-700">
              <div className="mb-1 text-xs text-stone-500">
                {c.page ? tr("Passage {n} · page {page}", { n: c.index + 1, page: c.page }) : tr("Passage {n}", { n: c.index + 1 })}
              </div>
              {c.text}
            </div>
          ))}
        </div>
      </Modal>
    </div>
  );
}
