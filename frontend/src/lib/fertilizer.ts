// Turns a dose of plant food into bags. The dose itself comes from the farmer's soil test or technician:
// we found no official Nepali figures for all five crops, so none are suggested.

/** Share of each fertiliser that is N, P₂O₅ and K₂O: the grades printed on the bags. */
export const GRADES = { urea: { n: 0.46 }, dap: { n: 0.18, p: 0.46 }, mop: { k: 0.6 } };
export const BAG_KG = 50;

export interface Bags {
  dap: number;
  urea: number;
  mop: number;
  /** DAP brings nitrogen too; more than asked when the dose has much phosphorus and little nitrogen. */
  extraN: number;
}

/** Kilograms of DAP, urea and potash (MOP) for a dose in kg per hectare. */
export function fertilizer(dose: { n: number; p: number; k: number }, areaHa: number): Bags {
  const dap = (dose.p * areaHa) / GRADES.dap.p;
  const left = dose.n * areaHa - dap * GRADES.dap.n;
  return { dap, urea: Math.max(left, 0) / GRADES.urea.n, mop: (dose.k * areaHa) / GRADES.mop.k, extraN: Math.max(-left, 0) };
}
