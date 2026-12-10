"use client";
import { KnowledgeManager } from "@/components/KnowledgeManager";
import { Alert, PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";

export default function KnowledgePage() {
  const { farm, canEdit } = useFarm();
  if (!canEdit) return <Alert>Only owners and managers can manage the knowledge base.</Alert>;
  return (
    <>
      <PageHeader
        title="Knowledge base"
        subtitle="Documents Krishi Copilot reads before answering. Shared guides are available to every farm; documents you add here stay private to your farm business."
      />
      <KnowledgeManager organization={farm.organization} canManageShared={false} searchFarm={farm.id} />
    </>
  );
}
