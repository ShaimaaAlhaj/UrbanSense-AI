/* IndexedDB-backed store for completed scenario runs. Chosen over
   sessionStorage/localStorage because a completed run's raw per-cell
   features can be multiple MB -- far past what those two safely hold -- and
   chosen over a backend run store to avoid adding server-side state to a
   stateless scientific API. Bounded to the newest MAX_RUNS records so it
   never grows without limit across a long browsing session. */
window.HeatRunStore = (() => {
 const DB_NAME = 'heat-runs', STORE = 'runs', DB_VERSION = 1, MAX_RUNS = 6;
 let dbPromise = null;

 function openDB() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
   if (!window.indexedDB) { reject(new Error('IndexedDB is not available in this browser')); return; }
   const req = indexedDB.open(DB_NAME, DB_VERSION);
   req.onupgradeneeded = () => {
    const db = req.result;
    if (!db.objectStoreNames.contains(STORE)) {
     const store = db.createObjectStore(STORE, { keyPath: 'run_id' });
     store.createIndex('createdAt', 'createdAt');
    }
   };
   req.onsuccess = () => resolve(req.result);
   req.onerror = () => reject(req.error || new Error('Could not open the local run store'));
  }).catch(e => { dbPromise = null; throw e; });
  return dbPromise;
 }

 function prune(db) {
  return new Promise((resolve, reject) => {
   const tx = db.transaction(STORE, 'readwrite');
   const idx = tx.objectStore(STORE).index('createdAt');
   let count = 0;
   const req = idx.openCursor(null, 'prev');
   req.onsuccess = e => {
    const cursor = e.target.result;
    if (!cursor) return;
    count++;
    if (count > MAX_RUNS) cursor.delete();
    cursor.continue();
   };
   req.onerror = () => reject(req.error);
   tx.oncomplete = () => resolve();
   tx.onerror = () => reject(tx.error);
  });
 }

 async function saveRun(run) {
  if (!run || !run.run_id) throw Error('A run record requires a run_id');
  const db = await openDB();
  await new Promise((resolve, reject) => {
   const tx = db.transaction(STORE, 'readwrite');
   tx.objectStore(STORE).put(run);
   tx.oncomplete = resolve;
   tx.onerror = () => reject(tx.error || new Error('Could not save the run locally'));
  });
  try { await prune(db); } catch { /* pruning failure does not invalidate the save that just succeeded */ }
  return run;
 }

 async function getRun(runId) {
  if (!runId) return null;
  const db = await openDB();
  return new Promise((resolve, reject) => {
   const tx = db.transaction(STORE, 'readonly');
   const req = tx.objectStore(STORE).get(runId);
   req.onsuccess = () => resolve(req.result || null);
   req.onerror = () => reject(req.error || new Error('Could not read the saved run'));
  });
 }

 return { saveRun, getRun, MAX_RUNS };
})();
