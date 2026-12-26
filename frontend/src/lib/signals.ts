// The sentence for each advisor signal and notification, in the reader's language.
// The server sends a code and its facts (backend/advisor/signals.py and notify.py).
import { adviceText, dayList, type Advice } from "@/components/Weather";
import { day, kg, npr, num } from "./format";
import { td, tr } from "./i18n";

export type Level = "red" | "amber" | "green" | "blue";

export interface Signal {
  code: string;
  level: Level;
  link: string;
  params: Record<string, unknown>;
  task: { due_date: string; cycle?: number } | null;
}

export function signalText(code: string, params: Record<string, unknown>): string {
  const p = params as Record<string, string> & Record<string, number> & { crops: string[]; dates: string[] };
  const crop = td(p.crop);
  const date = p.date ? day(p.date) : "";
  switch (code) {
    case "heavy_rain":
    case "cold_night":
    case "late_blight":
    case "heat":
    case "task_in_rain":
      return adviceText({ ...params, code } as unknown as Advice);
    case "blight_spreading":
      return tr("Late blight was found on a {crops} leaf, and the weather helps it spread: {days}. Check the whole field today.", { crops: p.crops.map((c) => td(c)).join(", "), days: dayList(p.dates) });
    case "disease_found":
      return tr("A recent {crop} photo looks like {disease}. Check the plants before you treat.", { crop, disease: td(p.disease) });
    case "nearby_disease":
      return tr("{n} other farms in your district found {disease} on {crop} lately. Check your own plants.", { n: p.farms, crop, disease: td(p.disease) });
    case "recheck_photo":
      return tr("{disease} was seen on the {crop} on {date}. Take a new photo to see if it is spreading.", { crop, disease: td(p.disease), date });
    case "looks_better":
      return tr("The newest {crop} photo ({date}) looks healthy after {disease}. Look at the rest of the field too.", { crop, disease: td(p.disease), date });
    case "water":
      return tr("{crop} needs about {mm} mm of water in the next {n} days ({m3} m³ on your field). Check the soil first.", { crop, mm: num(p.mm), m3: num(p.m3), n: p.days });
    case "soil_dry":
      return tr("The soil in {field} is dry: the sensor reads {pct}%, and you water below {limit}%.", { field: p.field, pct: num(p.pct), limit: num(p.limit) });
    case "sensor_silent":
      return tr("The sensor “{sensor}” in {field} has sent nothing since {date}. Check its battery and WiFi.", { sensor: p.sensor, field: p.field, date });
    case "harvest_due":
      return tr("{crop} should be ready around {date}, but no harvest is recorded yet.", { crop, date });
    case "harvest_wait":
      return tr("Do not pick the {crop} before {date}: {item} was used on it.", { crop, date, item: p.item });
    case "close_cycle":
      return tr("The {crop} season ended on {date}. If it is finished, close the crop cycle.", { crop, date });
    case "plan_next":
      return tr("It is time to plan the next season.");
    case "price_up":
      return tr("{crop} is up at Kalimati: {price}/kg, usually {usual}. You have {kg} not sold yet.", { crop, price: npr(p.price), usual: npr(p.usual), kg: kg(p.kg) });
    case "price_reached":
      return tr("{crop} reached {price}/kg at Kalimati. You asked to hear at {target}.", { crop, price: npr(p.price, 1), target: npr(p.target, 1) });
    case "price_below":
      return tr("{crop} fell to {price}/kg at Kalimati. You asked to hear at {target}.", { crop, price: npr(p.price, 1), target: npr(p.target, 1) });
    case "unsold":
      return tr("{kg} of {crop} is harvested but not recorded as sold.", { kg: kg(p.kg), crop });
    case "low_stock":
      return tr("Low stock: {items}", { items: `${p.item} (${num(p.quantity, 1)} ${td(p.unit)})` });
    case "loan_overdue":
      return tr("The loan from {lender} was due on {date}. {amount} is still owed.", { lender: p.lender, date, amount: npr(p.amount) });
    case "loan_due":
      return tr("The loan from {lender} is due on {date}. You owe {amount}.", { lender: p.lender, date, amount: npr(p.amount) });
    case "order_due":
      return tr("{buyer} waits for {kg} of {crop} on {date}.", { buyer: p.buyer, kg: kg(p.kg, 1), crop, date });
    case "order_late":
      return tr("{buyer} should have had {kg} of {crop} on {date}. Deliver it, or close the order.", { buyer: p.buyer, kg: kg(p.kg, 1), crop, date });
    case "order_short":
      return tr("You promised {promised} of {crop}, but about {short} may be missing.", { promised: kg(p.promised), crop, short: kg(p.kg) });
    case "buyer_owes":
      return tr("{buyer} has owed you {amount} for {n} days.", { buyer: p.buyer || tr("A buyer"), amount: npr(p.amount), n: p.days });
    case "over_budget":
      return tr("{crop} has cost {spent}; the plan was {planned}.", { crop, spent: npr(p.spent), planned: npr(p.planned) });
    case "tasks_overdue":
      return `${tr(p.n > 1 ? "{n} tasks are overdue." : "{n} task is overdue.", { n: p.n })} ${tr("Oldest: {task}", { task: td(p.task_title) })}`;
    case "task_assigned":
      return tr("{name} gave you a task: {task}", { name: p.by, task: td(p.task_title) });
    case "payment_sent":
      return tr("{org} sent a payment of {amount} for the {tier} plan.", { org: p.org, amount: npr(p.amount), tier: td(p.tier) });
    case "payment_approved":
      return tr("Payment received. Your {tier} plan runs until {date}.", { tier: td(p.tier), date: day(p.until) });
    case "payment_rejected":
      return tr("Your payment for the {tier} plan was not accepted: {reason}", { tier: td(p.tier), reason: p.reason });
    case "usage_low":
      return p.kind === "leaf_photos"
        ? tr("{org} has used most of its {n} leaf photo checks for this month. The count starts again on {date}.", { org: p.org, n: p.limit, date })
        : tr("{org} has used most of its {n} AI questions for this month. The count starts again on {date}.", { org: p.org, n: p.limit, date });
    case "usage_full":
      return p.kind === "leaf_photos"
        ? tr("{org} has used all of its {n} leaf photo checks for this month. The count starts again on {date}.", { org: p.org, n: p.limit, date })
        : tr("{org} has used all of its {n} AI questions for this month. The count starts again on {date}.", { org: p.org, n: p.limit, date });
    case "plan_ending":
      return tr("The {tier} plan of {org} ends on {date}.", { tier: td(p.tier), org: p.org, date });
    case "plan_ended":
      return tr("The {tier} plan of {org} ended on {date}. It is on the Free plan now; nothing was deleted.", { tier: td(p.tier), org: p.org, date });
  }
  return code; // a newer server may know more codes than this page
}

/** Title of the task that answers a signal, or null when no single task does. */
export function taskTitle(s: Signal): string | null {
  const p = s.params as Record<string, string> & { crops?: string[] };
  if (!s.task) return null;
  switch (s.code) {
    case "blight_spreading":
      return tr("Check {crop} for {disease}", { crop: (p.crops ?? []).map((c) => td(c)).join(", "), disease: td("Late blight") });
    case "disease_found":
    case "nearby_disease":
      return tr("Check {crop} for {disease}", { crop: td(p.crop), disease: td(p.disease) });
    case "recheck_photo":
      return tr("Take a new photo of the {crop}", { crop: td(p.crop) });
    case "water":
      return tr("Water the {crop}", { crop: td(p.crop) });
    case "soil_dry":
      return tr("Water the field {field}", { field: p.field });
    case "harvest_due":
      return tr("Harvest the {crop}", { crop: td(p.crop) });
    case "low_stock":
      return tr("Buy {item}", { item: p.item });
  }
  return null;
}
