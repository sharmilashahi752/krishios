import { num } from "./format";
import { tr, type Key } from "./i18n";

export interface Tier {
  id: number;
  code: string;
  name: string;
  price_month_npr: number;
  price_year_npr: number;
  max_farms: number | null;
  max_members: number | null;
  max_documents: number | null;
  ai_questions: number | null;
  leaf_photos: number | null;
}

export type LimitKey = "max_farms" | "max_members" | "ai_questions" | "leaf_photos" | "max_documents";

export interface Payment {
  id: number;
  number: string;
  organization: number;
  organization_name: string;
  tier: string;
  tier_name: string;
  period: "month" | "year";
  amount_npr: number;
  method: string;
  reference: string;
  status: "pending" | "approved" | "rejected";
  reason: string;
  created_at: string;
  reviewed_at: string | null;
  paid_until: string | null;
}

export interface Subscription {
  tier: string;
  tier_name: string;
  source: "trial" | "paid" | "gift" | null;
  ends_on: string | null;
  days_left: number | null;
  ended: { tier_name: string; source: string; on: string } | null;
  usage: Record<LimitKey, { used: number; limit: number | null }>;
  resets_on: string;
  /** Newest month first. */
  history?: { month: string; ai_questions: number; leaf_photos: number }[];
  /** Owners only. The last day of each plan if it is paid today. */
  if_paid?: Record<string, { month: string; year: string }>;
  pay?: { payment_instructions: string; support_contact: string };
  payments?: Payment[];
}

/** What everyone in the business may see. */
export type Allowance = Record<"ai_questions" | "leaf_photos", { used: number; limit: number | null }> & { resets_on: string };

export const LIMITS: { key: LimitKey; label: Key; counted: Key; one?: Key; monthly: boolean }[] = [
  { key: "max_farms", label: "Farms", counted: "farms", one: "farm", monthly: false },
  { key: "max_members", label: "People", counted: "people", one: "person", monthly: false },
  { key: "ai_questions", label: "AI questions", counted: "AI questions", monthly: true },
  { key: "leaf_photos", label: "Leaf photo checks", counted: "leaf photo checks", monthly: true },
  { key: "max_documents", label: "Private documents", counted: "private documents", monthly: false },
];

export const METHODS: Record<string, Key> = { esewa: "eSewa", khalti: "Khalti", bank: "Bank transfer", cash: "Cash" };

export const limitText = (v: number | null) => (v === null ? tr("Unlimited") : num(v));
