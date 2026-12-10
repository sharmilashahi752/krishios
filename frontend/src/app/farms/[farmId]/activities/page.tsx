"use client";
import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { num, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";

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
      <PageHeader title="Daily log" subtitle="What was done on the farm each day: spraying, weeding, irrigation, and how many hours it took." />
      <RecordsSection<Activity>
        listPath={`/activities/?farm=${farm.id}`}
        apiPath="/activities/"
        canAdd
        canEdit={(a) => canEdit || a.recorded_by === user?.id}
        addLabel="Log activity"
        columns={[
          { head: "Date", cell: (a) => a.date, className: "num whitespace-nowrap" },
          { head: "Crop", cell: (a) => a.crop_name ?? "Whole farm" },
          { head: "What was done", cell: (a) => a.description },
          { head: "Hours", cell: (a) => num(a.labour_hours, 1), className: "num" },
          { head: "By", cell: (a) => a.recorded_by_name },
        ]}
        fields={[
          { name: "date", label: "Date", type: "date", required: true },
          { name: "cycle", label: "Crop cycle", type: "select", options },
          { name: "description", label: "What was done", type: "textarea", required: true },
          { name: "labour_hours", label: "Labour hours", type: "number" },
        ]}
        newValues={() => ({ date: today() })}
        fromForm={(v) => ({ ...v, farm: farm.id, labour_hours: v.labour_hours ?? 0 })}
      />
    </>
  );
}
