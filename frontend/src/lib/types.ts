export type Role = "owner" | "manager" | "worker";

export interface User {
  id: number;
  username: string;
  first_name: string;
  email: string;
  is_staff: boolean;
  memberships?: { id: number; organization: number; organization_name: string; role: Role }[];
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
  items: PlanItem[];
}

export interface Plan extends PlanResult {
  id: number;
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
