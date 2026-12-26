export type Role = "owner" | "manager" | "worker";

export interface User {
  id: number;
  username: string;
  first_name: string;
  email: string;
  is_staff: boolean;
  memberships?: { id: number; organization: number; organization_name: string; role: Role }[];
  needs_own_password?: boolean; // still using the password a farm owner chose for them
}

/** A farm business (tenant). */
export interface Business {
  id: number;
  name: string;
  share_diseases: boolean;
  my_role: Role;
  farms: number;
  members: number;
}

export interface Invitation {
  id: number;
  organization: number;
  organization_name: string;
  username: string;
  role: Role;
  invited_by_name: string | null;
  created_at: string;
}

export interface Field {
  id: number;
  farm: number;
  name: string;
  area_ha: number;
  irrigated: boolean;
  soil_type: string;
}

export interface Farm {
  id: number;
  organization: number;
  organization_name: string;
  name: string;
  district: string;
  municipality: string;
  preferred_land_unit: string;
  notes: string;
  fields: Field[];
  total_area_ha: number;
  irrigated_area_ha: number;
  my_role: Role;
}

export interface Crop {
  id: number;
  name: string;
  name_ne: string;
  expected_yield_kg_per_ha: number;
  expected_price_npr_per_kg: number;
  cost_npr_per_ha: number;
  water_m3_per_ha: number;
  labour_days_per_ha: number;
  duration_days: number;
  seasons: string[];
  needs_irrigation: boolean;
  source: string;
  source_date: string | null;
  reviewed: boolean;
  active: boolean;
  updated_at: string;
  net_return_per_ha: number;
  break_even_price: number | null;
}

export interface Usage {
  used: number;
  limit: number;
  slack: number;
  binding: boolean;
  shadow_price: number | null;
}

export interface PlanItem {
  id?: number;
  crop: number;
  crop_name: string;
  price_npr_per_kg: number;
  yield_kg_per_ha: number;
  cost_npr_per_ha: number;
  water_m3_per_ha: number;
  labour_days_per_ha: number;
  min_area_ha: number;
  max_area_ha: number | null;
  suitable: boolean;
  suitability_note: string;
  area_ha: number;
  /** Fields chosen by the rotation planner: [field id, ha]. */
  field_areas?: [number, number][];
  expected_revenue: number;
  expected_cost: number;
  expected_profit: number;
  break_even_price: number | null;
  net_return_per_ha: number;
}

export interface PlanResult {
  solver_status: string;
  solver_message: string;
  expected_revenue: number;
  expected_cost: number;
  expected_profit: number;
  usage: Record<string, Usage>;
  checks_passed?: boolean;
  risk?: PlanRisk;
  items: PlanItem[];
}

export type RiskGoal = "profit" | "balanced" | "safe";

/** Profit spread of a plan over simulated seasons (backend planner/optimizer.py). */
export interface PlanRisk {
  goal: RiskGoal;
  expected_profit: number;
  bad_season_profit: number; // average of the worst 10% of seasons
  p10: number;
  chance_of_loss: number;
  crops_used: number;
  price_swings?: Record<string, { swing: number; years: number; from: number; to: number; sources?: string[] }>;
}

export interface Plan extends PlanResult {
  id: number;
  risk_goal?: RiskGoal;
  farm: number;
  name: string;
  season: string;
  start_date: string;
  land_ha: number;
  budget_npr: number;
  water_m3: number | null;
  labour_days: number | null;
  max_share: number;
  status: "draft" | "approved" | "archived";
  created_at: string;
  created_by_name: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
}

export interface Cycle {
  id: number;
  farm: number;
  field: number | null;
  field_name: string | null;
  crop: number;
  crop_name: string;
  area_ha: number;
  start_date: string;
  expected_end_date: string | null;
  status: string;
  planned_yield_kg: number;
  planned_revenue: number;
  planned_cost: number;
  notes: string;
  from_plan: number | null;
}

export interface Task {
  id: number;
  farm: number;
  cycle: number | null;
  crop_name: string | null;
  title: string;
  due_date: string | null;
  status: "todo" | "doing" | "done";
  assigned_to: number | null;
  assigned_to_name: string | null;
  notes: string;
  completed_at: string | null;
}

export interface Member {
  id: number;
  user: User;
  role: Role;
}

export interface Disease {
  id: number;
  crop: number | null;
  crop_name: string | null;
  label: string;
  name: string;
  name_ne: string;
  is_healthy: boolean;
  pathogen: string;
  symptoms: string;
  management: string;
  prevention: string;
  severity: "low" | "medium" | "high";
  source: string;
}

export interface Inspection {
  id: number;
  farm: number;
  cycle: number | null;
  crop: number | null;
  crop_name: string | null;
  image_url: string;
  status: "confident" | "uncertain" | "no_model" | "failed";
  disease: number | null;
  disease_detail: Disease | null;
  predicted_label: string;
  confidence: number | null;
  top_k: { label: string; confidence: number }[];
  quality: { width?: number; height?: number; brightness?: number; sharpness?: number; leaf_share?: number; warnings?: string[]; ok?: boolean };
  model_version: string;
  notes: string;
  feedback: "" | "correct" | "wrong";
  corrected_disease: number | null;
  corrected_disease_name: string | null;
  created_by_name: string | null;
  created_at: string;
  reasons: string[];
  second_opinion: { answer: string; certainty: "low" | "medium" | "high"; seen: string; check: string } | null;
}

export interface Citation {
  n: number;
  chunk: number;
  document: number;
  title: string;
  source: string;
  page: number | null;
  excerpt: string;
}

export interface ProposedAction {
  id: number;
  type: "task" | "expense" | "harvest" | "sale" | "activity" | "stock" | "price_alert";
  status: "pending" | "confirmed" | "rejected";
  summary: string;
  data: Record<string, unknown>;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  tool_calls: { tool: string; label: string; args: Record<string, unknown> }[];
  actions: ProposedAction[];
  mode: string;
  created_at: string;
}

export interface Conversation {
  id: number;
  farm: number;
  title: string;
  created_at: string;
  updated_at: string;
  messages?: ChatMessage[];
}

export interface KnowledgeDoc {
  id: number;
  organization: number | null;
  title: string;
  source: string;
  status: "ready" | "failed" | "processing";
  error: string;
  chunk_count: number;
  embedded: boolean;
  shared: boolean;
  uploaded_by_name: string | null;
  created_at: string;
}
