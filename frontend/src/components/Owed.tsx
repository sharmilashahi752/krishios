import { npr } from "@/lib/format";
import { tr } from "@/lib/i18n";

import { Badge } from "./ui";

/** "Rs 4,000 owed" for a record bought or sold on credit, otherwise "Paid". */
export function Owed({ due }: { due: number }) {
  return due > 0.005 ? <Badge tone="amber">{tr("{amount} owed", { amount: npr(due) })}</Badge> : <span className="text-stone-400">{tr("Paid")}</span>;
}
