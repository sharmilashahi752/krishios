// Leaf photos that wait on this phone. They are too big for localStorage, so they are in IndexedDB,
// under the key of their waiting record (offline.ts).
const NAME = "krishios";
const STORE = "photos";

function open(): Promise<IDBDatabase> {
  return new Promise((done, fail) => {
    const r = indexedDB.open(NAME, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onsuccess = () => done(r.result);
    r.onerror = () => fail(r.error);
  });
}

async function run<T>(mode: IDBTransactionMode, act: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  try {
    return await new Promise<T>((done, fail) => {
      const t = db.transaction(STORE, mode);
      const r = act(t.objectStore(STORE));
      t.oncomplete = () => done(r.result); // only now is it really on the disk
      t.onerror = t.onabort = () => fail(t.error);
    });
  } finally {
    db.close();
  }
}

export const keepPhoto = (key: string, photo: Blob) => run("readwrite", (s) => s.put(photo, key));
export const keptPhoto = (key: string) => run<Blob | undefined>("readonly", (s) => s.get(key));
export const dropPhoto = (key: string) => run("readwrite", (s) => s.delete(key)).catch(() => {});
