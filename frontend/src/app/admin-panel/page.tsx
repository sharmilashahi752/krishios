"use client";
import { AppShell } from "@/components/AppShell";
import { KnowledgeManager } from "@/components/KnowledgeManager";
import { Alert, Badge, Card, Loading, PageHeader, Stat, Status, Table, Td, TextLink } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";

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
  tenants: { id: number; name: string; members: number; farms: number; created_at: string }[];
}

export default function AdminPanel() {
  const user = useRequireUser();
  const staff = !!user?.is_staff;
  const { data: s } = useFetch<Stats>(staff ? "/admin/stats/" : null);
  const { data: vision } = useFetch<{ available: boolean; error: string | null; classes: number; version: string | null; threshold: number }>(staff ? "/vision/status/" : null);
  const { data: copilot } = useFetch<{ gemini: boolean; model: string | null; embedding_model: string | null; vector_store: string; documents: number }>(staff ? "/copilot/status/" : null);

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader title="Platform admin" subtitle="Super admin view of KrishiOS: tenants, shared crop and disease data, AI services and the shared knowledge base. Private farm records are not shown here." />
        {user && !staff ? (
          <Alert>Platform admins only.</Alert>
        ) : !s ? (
          <Loading />
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat icon="people" label="Farm businesses" value={s.organizations} sub={`${s.users} users`} />
              <Stat icon="farms" label="Farms" value={s.farms} />
              <Stat icon="camera" label="Leaf photos checked" value={s.inspections} sub={`${s.inspections_uncertain} uncertain · ${s.inspections_wrong} marked wrong`} />
              <Stat icon="copilot" label="Copilot chats" value={s.conversations} sub={`${s.shared_documents} shared · ${s.private_documents} private documents`} />
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="AI services" icon="sparkle">
                <ul className="space-y-3 text-sm">
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">Krishi Vision model</span>
                      <span className="block text-stone-500">{vision?.available ? `${vision.classes} classes · version ${vision.version} · threshold ${Math.round(vision.threshold * 100)}%` : vision?.error}</span>
                    </span>
                    <Status tone={vision?.available ? "green" : "amber"}>{vision?.available ? "running" : "not installed"}</Status>
                  </li>
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">Krishi Copilot (Gemini)</span>
                      <span className="block text-stone-500">{copilot?.gemini ? `${copilot.model} · embeddings ${copilot.embedding_model}` : "GEMINI_API_KEY not set: offline answers only"}</span>
                    </span>
                    <Status tone={copilot?.gemini ? "green" : "amber"}>{copilot?.gemini ? "online" : "offline"}</Status>
                  </li>
                  <li className="flex items-start justify-between gap-3">
                    <span>
                      <span className="font-medium">Vector store</span>
                      <span className="block text-stone-500">{copilot?.vector_store}</span>
                    </span>
                    <Status tone={copilot?.vector_store === "pgvector" ? "green" : "stone"}>{copilot?.vector_store === "pgvector" ? "pgvector" : "dev"}</Status>
                  </li>
                </ul>
              </Card>
              <Card title="Reference data" icon="crop">
                <ul className="space-y-3 text-sm">
                  <li className="flex justify-between">
                    <span>
                      Crops <span className="text-stone-500">({s.crops_unreviewed} not reviewed)</span>
                    </span>
                    <TextLink href="/crops">{s.crops} crops</TextLink>
                  </li>
                  <li className="flex justify-between">
                    <span>Disease library</span>
                    <TextLink href="/diseases">{s.diseases} entries</TextLink>
                  </li>
                  <li className="flex justify-between">
                    <span>Django admin (users, raw data)</span>
                    <a className="text-sm font-medium text-brand-600 hover:text-brand-700" href={API_URL.replace(/\/api$/, "/admin/")} target="_blank" rel="noreferrer">
                      Open ›
                    </a>
                  </li>
                </ul>
              </Card>
            </div>

            <Card title="Tenants" icon="people">
              <Table head={["Farm business", "Members", "Farms", "Joined"]} empty={s.tenants.length === 0}>
                {s.tenants.map((t) => (
                  <tr key={t.id}>
                    <Td className="font-medium">{t.name}</Td>
                    <Td className="num">{t.members}</Td>
                    <Td className="num">{t.farms}</Td>
                    <Td className="text-stone-500">{new Date(t.created_at).toLocaleDateString()}</Td>
                  </tr>
                ))}
              </Table>
            </Card>

            <div>
              <h2 className="mb-3 flex items-center gap-2 text-[1rem] font-semibold">
                Shared knowledge base <Badge>visible to every farm</Badge>
              </h2>
              <KnowledgeManager organization={null} canManageShared />
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
