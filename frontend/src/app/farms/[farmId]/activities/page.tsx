"use client";
import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { day, num, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr } from "@/lib/i18n";

interface Activity {
  id: number;
  cycle: number | null;
  crop_name: string | null;
  date: string;
  description: string;
  labour_hours: number;
  recorded_by: number;
  recorded_by_name: string;
}

export default function ActivitiesPage() {
  const { farm, canEdit } = useFarm();
  const { user } = useAuth();
  const { options } = useCycleOptions(farm.id);
  return (
    <>
      <PageHeader title={tr("Daily log")} subtitle={tr("What was done on the farm each day: spraying, weeding, irrigation, and how many hours it took.")} />
      <RecordsSection<Activity>
        listPath={`/activities/?farm=${farm.id}`}
        apiPath="/activities/"
        canAdd
        canEdit={(a) => canEdit || a.recorded_by === user?.id}
        addLabel={tr("Log activity")}
        columns={[
          { head: tr("Date"), cell: (a) => day(a.date), className: "num whitespace-nowrap" },
          { head: tr("Crop"), cell: (a) => td(a.crop_name) ?? tr("Whole farm") },
          { head: tr("What was done"), cell: (a) => a.description },
          { head: tr("Hours"), cell: (a) => num(a.labour_hours, 1), className: "num" },
          { head: tr("By"), cell: (a) => a.recorded_by_name },
        ]}
        fields={[
          { name: "date", label: tr("Date"), type: "date", required: true },
          { name: "cycle", label: tr("Crop cycle"), type: "select", options },
          { name: "description", label: tr("What was done"), type: "textarea", required: true },
          { name: "labour_hours", label: tr("Labour hours"), type: "number" },
        ]}
        waitLabel={(v) => `${tr("Daily log")}, ${day(String(v.date))}: ${String(v.description).slice(0, 60)}`}
        newValues={() => ({ date: today() })}
        fromForm={(v) => ({ ...v, farm: farm.id, labour_hours: v.labour_hours ?? 0 })}
      />
    </>
  );
}
