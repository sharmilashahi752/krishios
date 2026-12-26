"use client";
import { useState } from "react";

import { AdminBilling } from "@/components/AdminBilling";
import { AdminGrowth } from "@/components/AdminGrowth";
import { AdminProblems } from "@/components/AdminProblems";
import { AppShell } from "@/components/AppShell";
import { KnowledgeManager } from "@/components/KnowledgeManager";
import { ResetCodeModal, type ResetCodeInfo } from "@/components/ResetCode";
import { Alert, Badge, Button, Card, Input, Loading, PageHeader, Stat, Status, TextLink } from "@/components/ui";
import { API_URL, orAlert, post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface Stats {
  organizations: number;
  users: number;
  farms: number;
  crops: number;
  crops_unreviewed: number;
  diseases: number;
  inspections: number;
  inspections_uncertain: number;
  inspections_wrong: number;
  shared_documents: number;
  private_documents: number;
  conversations: number;
}

export default function AdminPanel() {
  const user = useRequireUser();
  const staff = !!user?.is_staff;
  const { data: s } = useFetch<Stats>(staff ? "/admin/stats/" : null);
  const { data: vision } = useFetch<{ available: boolean; error: string | null; classes: number; version: string | null; threshold: number; crop_thresholds?: Record<string, number> }>(staff ? "/vision/status/" : null);
  const { data: copilot } = useFetch<{ gemini: boolean; model: string | null; embedding_model: string | null; vector_store: string; documents: number }>(staff ? "/copilot/status/" : null);

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader title={tr("Platform admin")} subtitle={tr("Super admin view of KrishiOS: tenants, shared crop and disease data, AI services and the shared knowledge base. Private farm records are not shown here.")} />
        {user && !staff ? (
          <Alert>{tr("Platform admins only.")}</Alert>
        ) : !s ? (
          <Loading />
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat icon="people" label={tr("Farm businesses")} value={s.organizations} sub={tr("{n} users", { n: s.users })} />
              <Stat icon="farms" label={tr("Farms")} value={s.farms} />
              <Stat icon="camera" label={tr("Leaf photos checked")} value={s.inspections} sub={tr("{uncertain} uncertain · {wrong} marked wrong", { uncertain: s.inspections_uncertain, wrong: s.inspections_wrong })} />
              <Stat icon="copilot" label={tr("Copilot chats")} value={s.conversations} sub={tr("{shared} shared · {private} private documents", { shared: s.shared_documents, private: s.private_documents })} />
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card title={tr("AI services")} icon="sparkle">
                <ul className="space-y-3 text-sm">
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">{tr("Krishi Vision model")}</span>
                      <span className="block text-stone-500">{vision?.available ? tr("{n} classes · version {version} · threshold {pct}%", {
                            n: vision.classes,
                            version: vision.version ?? "–",
                            pct: vision.crop_thresholds && Object.keys(vision.crop_thresholds).length
                              ? Object.entries(vision.crop_thresholds).map(([c, t]) => `${td(c[0].toUpperCase() + c.slice(1))} ${Math.round(t * 100)}`).join("%, ")
                              : Math.round(vision.threshold * 100),
                          }) : td(vision?.error)}</span>
                    </span>
                    <Status tone={vision?.available ? "green" : "amber"}>{vision?.available ? tr("running") : tr("not installed")}</Status>
                  </li>
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">{tr("Krishi Copilot (Gemini)")}</span>
                      <span className="block text-stone-500">{copilot?.gemini ? tr("{model} · embeddings {embedding}", { model: copilot.model ?? "–", embedding: copilot.embedding_model ?? "–" }) : tr("GEMINI_API_KEY not set: offline answers only")}</span>
                    </span>
                    <Status tone={copilot?.gemini ? "green" : "amber"}>{copilot?.gemini ? tr("online") : tr("offline")}</Status>
                  </li>
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">{tr("Vector store")}</span>
                      <span className="block text-stone-500">{copilot?.vector_store}</span>
                    </span>
                    <Status tone={copilot?.vector_store === "pgvector" ? "green" : "stone"}>{copilot?.vector_store === "pgvector" ? "pgvector" : tr("dev")}</Status>
                  </li>
                </ul>
              </Card>
              <Card title={tr("Reference data")} icon="crop">
                <ul className="space-y-3 text-sm">
                  <li className="flex justify-between">
                    <span>
                      {tr("Crops")} <span className="text-stone-500">{tr("({n} not reviewed)", { n: s.crops_unreviewed })}</span>
                    </span>
                    <TextLink href="/crops">{tr("{n} crops", { n: s.crops })}</TextLink>
                  </li>
                  <li className="flex justify-between">
                    <span>{tr("Disease library")}</span>
                    <TextLink href="/diseases">{tr("{n} entries", { n: s.diseases })}</TextLink>
                  </li>
                  <li className="flex justify-between">
                    <span>{tr("Django admin (users, raw data)")}</span>
                    <a className="text-sm font-medium text-brand-600 hover:text-brand-700" href={API_URL.replace(/\/api$/, "/admin/")} target="_blank" rel="noreferrer">
                      {tr("Open ›")}
                    </a>
                  </li>
                </ul>
              </Card>
            </div>

            <AdminProblems />
            <AdminBilling />
            <AdminGrowth />
            <ResetPasswordCard />

            <div>
              <h2 className="mb-3 flex items-center gap-2 text-[1rem] font-semibold">
                {tr("Shared knowledge base")} <Badge>{tr("visible to every farm")}</Badge>
              </h2>
              <KnowledgeManager organization={null} canManageShared />
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

/** For farm owners who forgot their password: nobody in their business can help them. */
function ResetPasswordCard() {
  const [username, setUsername] = useState("");
  const [code, setCode] = useState<ResetCodeInfo | null>(null);
  const [off, setOff] = useState<string | null>(null);
  return (
    <Card title={tr("Reset a password")} icon="shield">
      <p className="mb-3 text-sm text-stone-500">{tr("Check that the person asking really owns the account before you give them a code.")}</p>
      <form
        className="flex max-w-md gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          await orAlert(async () => {
            setCode(await post<ResetCodeInfo>("/admin/reset-code/", { username }));
            setUsername("");
          });
        }}
      >
        <Input value={username} onChange={(e) => setUsername(e.target.value)} placeholder={tr("Username")} aria-label={tr("Username")} autoCapitalize="none" required />
        <Button type="submit" className="shrink-0">
          {tr("Make code")}
        </Button>
      </form>
      <Button
        type="button"
        size="sm"
        variant="ghost"
        className="mt-2"
        disabled={!username}
        onClick={async () => {
          if (!confirm(tr("Switch off two-step sign-in for {name}? Only do this for someone who lost the phone and the recovery codes, after checking who they are.", { name: username }))) return;
          await orAlert(async () => {
            await post("/admin/two-step-off/", { username });
            setOff(username);
          });
        }}
      >
        {tr("Lost phone: switch off two-step sign-in")}
      </Button>
      {off && <Alert tone="green">{tr("Two-step sign-in is off for {name}.", { name: off })}</Alert>}
      <ResetCodeModal info={code} onClose={() => setCode(null)} />
    </Card>
  );
}
