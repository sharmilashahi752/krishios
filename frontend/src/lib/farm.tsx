"use client";
import { createContext, useContext, type ReactNode } from "react";

import type { Farm, Role } from "./types";

interface FarmCtx {
  farm: Farm;
  role: Role;
  canEdit: boolean; // owner or manager
  isOwner: boolean;
  unit: string;
  reloadFarm: () => void;
}

const Ctx = createContext<FarmCtx | null>(null);

export function FarmProvider({ farm, reloadFarm, children }: { farm: Farm; reloadFarm: () => void; children: ReactNode }) {
  const role = farm.my_role;
  return (
    <Ctx.Provider value={{ farm, role, canEdit: role === "owner" || role === "manager", isOwner: role === "owner", unit: farm.preferred_land_unit, reloadFarm }}>
      {children}
    </Ctx.Provider>
  );
}

export function useFarm() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useFarm outside FarmProvider");
  return c;
}
