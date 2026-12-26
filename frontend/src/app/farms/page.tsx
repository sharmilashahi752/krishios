"use client";
import Link from "next/link";
import { useState } from "react";

import { AllFarms, type FarmRow } from "@/components/AllFarms";
import { Icon } from "@/components/Icon";
import { MyInvitations } from "@/components/Invitations";
import { RecordForm } from "@/components/RecordForm";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Loading, Modal, PageHeader } from "@/components/ui";
import { post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { area, LAND_UNITS } from "@/lib/format";
import { useDistricts } from "@/lib/districts";
import { useFetch } from "@/lib/hooks";
import type { Farm } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

/** Only then are the figures of all farms worth asking for. Workers do not see money. */
const groupsWithMany = (farms: Farm[] | null) => Boolean(farms?.some((f) => f.my_role !== "worker" && farms.some((g) => g.id !== f.id && g.organization === f.organization)));

export default function FarmsPage() {
  const user = useRequireUser();
  const { data: farms, reload } = useFetch<Farm[]>(user ? "/farms/" : null);
  const many = groupsWithMany(farms);
  const { data: figures } = useFetch<{ farms: FarmRow[] }>(many ? "/dashboard/" : null);
  const [open, setOpen] = useState(false);
  const districts = useDistricts(open);
  const ownerOrgs = user?.memberships?.filter((m) => m.role === "owner") ?? [];

  // Someone may belong to several businesses; keep their farms apart.
  const groups: { id: number; name: string; farms: Farm[] }[] = [];
  for (const f of farms ?? []) {
    const g = groups.find((x) => x.id === f.organization);
    if (g) g.farms.push(f);
    else groups.push({ id: f.organization, name: f.organization_name, farms: [f] });
  }

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader
          title={tr("My farms")}
          subtitle={tr("Each farm keeps its own fields, plans and records. Only members of your farm business can see them.")}
          actions={ownerOrgs.length > 0 && <Button icon="plus" onClick={() => setOpen(true)}>{tr("New farm")}</Button>}
        />
        <MyInvitations onJoined={reload} />
        {!farms ? (
          <Loading />
        ) : farms.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-12 text-center text-stone-500">
            {tr("No farms yet.")} {ownerOrgs.length > 0 ? tr("Add your first farm to get started.") : tr("Ask your farm owner to add you.")}
          </div>
        ) : (
          <div className="space-y-8">
            {groups.map((g) => (
              <section key={g.id}>
                {groups.length > 1 && <h2 className="mb-3 text-[0.9375rem] font-semibold text-stone-600">{g.name}</h2>}
                {figures && <AllFarms rows={figures.farms.filter((r) => r.organization_id === g.id)} unit={g.farms[0].preferred_land_unit} />}
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {g.farms.map((f) => (
                    <Link
                      key={f.id}
                      href={`/farms/${f.id}`}
                      className="group rounded-2xl border border-line bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-[0_10px_30px_-12px_rgba(22,137,74,0.35)]"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-3">
                          <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                            <Icon name="sprout" className="h-5 w-5" />
                          </span>
                          <div>
                            <h2 className="text-[1rem] font-semibold">{f.name}</h2>
                            <p className="text-sm text-stone-500">{[f.municipality, f.district].filter(Boolean).join(", ") || tr("Location not set")}</p>
                          </div>
                        </div>
                        <Badge tone="green">{td(f.my_role)}</Badge>
                      </div>
                      <div className="mt-5 flex items-center gap-3 border-t border-line pt-4 text-sm">
                        <span className="text-ink">
                          <span className="font-semibold">{f.fields.length}</span> <span className="text-stone-500">{tr("fields")}</span>
                        </span>
                        <span className="h-4 w-px bg-line" />
                        <span className="font-semibold">{area(f.total_area_ha, f.preferred_land_unit)}</span>
                        <span className="ml-auto truncate text-xs text-stone-500">{f.organization_name}</span>
                      </div>
                    </Link>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
        <Modal open={open} onClose={() => setOpen(false)} title={tr("Add a farm")}>
          <RecordForm
            fields={[
              { name: "organization", label: tr("Farm business"), type: "select", required: true, options: ownerOrgs.map((m) => ({ value: m.organization, label: m.organization_name })) },
              { name: "name", label: tr("Farm name"), required: true },
              { name: "district", label: tr("District"), type: "select", options: districts ?? [], hint: tr("Used for the weather forecast.") },
              { name: "municipality", label: tr("Municipality") },
              { name: "preferred_land_unit", label: tr("Land unit you use"), type: "select", required: true, options: Object.entries(LAND_UNITS).filter(([k]) => k !== "aana").map(([k, v]) => ({ value: k, label: tr(v.label) })) },
            ]}
            initial={{ organization: ownerOrgs[0]?.organization, preferred_land_unit: "ropani" }}
            onSubmit={(v) => post("/farms/", { ...v, district: v.district ?? "" })}
            onDone={() => {
              setOpen(false);
              reload();
            }}
          />
        </Modal>
      </div>
    </AppShell>
  );
}
