import Dexie, { type Table } from 'dexie';
import { createState, migrateState, type AppState } from './engine';

class LexiconDB extends Dexie {
  state!: Table<{ key: string; value: AppState; revision?: string }, string>;
  recovery!: Table<{ id: string; value: AppState }, string>;
  constructor() { super('daily-lexicon-v1'); this.version(1).stores({ state: 'key', recovery: 'id' }); }
}
const db = new LexiconDB();

export class ProfileConflictError extends Error {
  constructor() { super('另一页面已更新本机学习档案。本次操作未保存，请重新载入档案。'); }
}

// Only called inside the transaction replacing the main profile. A failed
// write must also roll back insertion and pruning of recovery snapshots.
async function preserveRecovery(value: AppState) {
  const ids = await db.recovery.orderBy('id').primaryKeys();
  const previous = ids.at(-1);
  const timestamp = previous ? Math.max(Date.now(),Date.parse(previous)+1) : Date.now();
  await db.recovery.add({id:new Date(timestamp).toISOString(),value});
  if (ids.length >= 5) await db.recovery.bulkDelete(ids.slice(0,-4));
}

export function loadState() {
  return db.transaction('rw',db.state,db.recovery,async()=>{
    const row = await db.state.get('main');
    const saved = row?.value;
    const value = saved ? migrateState(saved) : createState();
    if (saved && (saved.packId!==value.packId || saved.contentVersion!==value.contentVersion)) {
      await preserveRecovery(saved);
    }
    const changed = !row?.revision || saved!==value;
    const revision = changed ? crypto.randomUUID() : row.revision!;
    if (changed) await db.state.put({key:'main',value,revision});
    return {value,revision,hasRecovery: (await db.recovery.count())>0};
  });
}

export async function readCurrent(revision: string) {
  const row = await db.state.get('main');
  if (!row || row.revision!==revision) throw new ProfileConflictError();
  return row.value;
}

export function persistState(value: AppState, expectedRevision: string, preserve = false) {
  return db.transaction('rw',db.state,db.recovery,async()=>{
    const previous = await readCurrent(expectedRevision);
    if (preserve) await preserveRecovery(previous);
    const revision = crypto.randomUUID();
    await db.state.put({key:'main',value,revision});
    return revision;
  });
}

export async function latestRecovery() { return (await db.recovery.orderBy('id').last())?.value; }
