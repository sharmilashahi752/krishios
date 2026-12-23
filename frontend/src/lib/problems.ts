// Tells the platform admin that a page broke. The server removes numbers and quoted words.
import { api, isSignedIn } from "./api";

const told = new Set<string>();

export function reportProblem(e: unknown) {
  const error = e instanceof Error ? `${e.name}: ${e.message}` : "";
  if (!error || told.has(error) || told.size >= 5 || !isSignedIn()) return;
  told.add(error);
  api("/problems/", { method: "POST", body: { page: location.pathname, error } }).catch(() => {});
}

export function watchForProblems() {
  const listen = (e: ErrorEvent) => reportProblem(e.error);
  window.addEventListener("error", listen);
  return () => window.removeEventListener("error", listen);
}
