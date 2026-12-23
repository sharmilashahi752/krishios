// The last copy of the lists needed in the field, for when there is no internet.
// Nothing about money is kept, and signing out removes it all.
const PREFIX = "krishios.saved:";
const KEEP = [/^\/auth\/me\/$/, /^\/farms\/$/, /^\/farms\/\d+\/((summary|weather)\/)?$/, /^\/tasks\/\?/, /^\/activities\/\?/, /^\/harvests\/\?/, /^\/cycles\/\?/, /^\/inspections\/\?/, /^\/diseases\/$/, /^\/vision\/status\/$/];
const MONEY = /cost|revenue|price|npr|profit|^money$|^season$/; // the season on the dashboard is its budget

export function saveCopy(path: string, data: unknown) {
  if (!KEEP.some((k) => k.test(path))) return;
  try {
    localStorage.setItem(PREFIX + path, JSON.stringify({ at: Date.now(), data }, (key, v) => (MONEY.test(key) ? undefined : v)));
  } catch {
    localStorage.removeItem(PREFIX + path); // storage is full; an old copy would mislead
  }
}

export function savedCopy(path: string): { at: number; data: unknown } | null {
  const s = localStorage.getItem(PREFIX + path);
  return s ? JSON.parse(s) : null;
}

export function forgetCopies() {
  for (const key of Object.keys(localStorage)) if (key.startsWith(PREFIX)) localStorage.removeItem(key);
}
