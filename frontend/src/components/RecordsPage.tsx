"use client";
// List + add/edit/delete for one kind of farm record.
import { useEffect, useState, type ReactNode } from "react";

import { del, orAlert, patch, post } from "@/lib/api";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { changesTo, onSent, saveOrWait, useWaiting } from "@/lib/offline";

import { RecordForm, type FieldSpec } from "./RecordForm";
import { Alert, Button, Card, Loading, Modal, Table, Td } from "./ui";

export interface Column<T> {
  head: string;
  cell: (row: T) => ReactNode;
  className?: string;
}

export function RecordsSection<T extends { id: number }>({
  title,
  listPath,
  apiPath,
  columns,
  fields,
  newValues,
  toForm,
  fromForm = (v) => v,
  canAdd,
  canEdit = () => canAdd,
  addLabel = tr("Add"),
  actions,
  footer,
  onChange,
  waitLabel,
}: {
  title?: string;
  listPath: string;
  apiPath: string; // e.g. "/expenses/"
  columns: Column<T>[];
  fields: FieldSpec[];
  newValues: () => Record<string, unknown>;
  toForm?: (row: T) => Record<string, unknown>;
  fromForm?: (v: Record<string, unknown>) => Record<string, unknown>;
  canAdd: boolean;
  canEdit?: (row: T) => boolean;
  addLabel?: string;
  actions?: ReactNode;
  footer?: (rows: T[]) => ReactNode;
  onChange?: () => void;
  /** Lets a new record wait on the phone when there is no internet, under this name. */
  waitLabel?: (v: Record<string, unknown>) => string;
}) {
  const { data: rows, error, reload } = useFetch<T[]>(listPath);
  const waiting = useWaiting();
  const data = rows?.map((r) => ({ ...r, ...changesTo(`${apiPath}${r.id}/`, waiting) })) ?? null;
  useEffect(() => onSent(reload), [reload]);
  const [editing, setEditing] = useState<T | "new" | null>(null);
  const done = () => {
    setEditing(null);
    reload();
    onChange?.();
  };

  return (
    <Card
      title={title}
      actions={
        <>
          {actions}
          {canAdd && <Button size="sm" icon="plus" onClick={() => setEditing("new")}>{addLabel}</Button>}
        </>
      }
    >
      {!data ? (
        error ? <Alert>{error}</Alert> : <Loading />
      ) : (
        <>
          <Table head={[...columns.map((c) => c.head), ""]} empty={data.length === 0}>
            {data.map((row) => (
              <tr key={row.id}>
                {columns.map((c, i) => (
                  <Td key={i} className={c.className}>
                    {c.cell(row)}
                  </Td>
                ))}
                <Td className="text-right">
                  {canEdit(row) && (
                    <Button size="sm" variant="ghost" onClick={() => setEditing(row)}>
                      {tr("Edit")}
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
          {footer?.(data)}
        </>
      )}
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? addLabel : tr("Edit")}>
        {editing !== null && (
          <>
            <RecordForm
              fields={fields}
              initial={editing === "new" ? newValues() : (toForm ?? ((r) => r as unknown as Record<string, unknown>))(editing)}
              onSubmit={(v) => (editing === "new" ? (waitLabel ? saveOrWait("POST", apiPath, fromForm(v), waitLabel(v)) : post(apiPath, fromForm(v))) : patch(`${apiPath}${editing.id}/`, fromForm(v)))}
              onDone={done}
            />
            {editing !== "new" && (
              <Button
                variant="danger"
                size="sm"
                className="mt-2"
                onClick={async () => {
                  if (!confirm(tr("Delete this record?"))) return;
                  await orAlert(async () => {
                    await del(`${apiPath}${editing.id}/`);
                    done();
                  });
                }}
              >
                {tr("Delete")}
              </Button>
            )}
          </>
        )}
      </Modal>
    </Card>
  );
}
