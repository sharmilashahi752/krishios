// Shared Recharts styling so every chart matches the KrishiOS UI.
import { npr, nprShort } from "@/lib/format";

export const C = {
  brand: "#1fa65c",
  brandSoft: "#aeeac6",
  amber: "#f5b544",
  red: "#ef4444",
  sky: "#38bdf8",
  stone: "#a8a29e",
  grid: "#ebebea",
  tick: "#78716c",
};

export const PALETTE = ["#1fa65c", "#38bdf8", "#f5b544", "#a78bfa", "#fb7185", "#14b8a6", "#78716c"];

export const axis = { fontSize: 12, axisLine: false, tickLine: false, tick: { fill: C.tick } } as const;
export const moneyAxis = { ...axis, tickFormatter: (v: number) => nprShort(v) };
export const grid = { stroke: C.grid, strokeDasharray: "4 4", vertical: false } as const;
export const tooltip = {
  formatter: (v: unknown) => npr(Number(v)),
  cursor: { fill: "#f6f6f5" },
  contentStyle: { borderRadius: 12, border: "1px solid #ebebea", boxShadow: "0 8px 24px -12px rgba(0,0,0,.2)", fontSize: 13 },
};
export const legend = {
  iconType: "circle" as const,
  iconSize: 8,
  wrapperStyle: { fontSize: 13 },
  formatter: (v: string) => <span style={{ color: "#57534e" }}>{v}</span>,
};
