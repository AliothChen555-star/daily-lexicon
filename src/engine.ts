import { DefaultScheduler, Rating } from 'ts-fsrs';
import { z } from 'zod';
import { content, wordIds, wordById, families, acceptedPackIds, catalogVersion, isPublishedSemanticOrder, historicalCatalogs, legacyCatalog, courseVersion } from './content';

const createScheduler = () => DefaultScheduler({
  version: 'FSRS-6', desiredRetention: 0.9, enableFuzz: false,
  learningSteps: ['1m', '10m'], relearningSteps: ['10m'], maximumInterval: 36500,
});
type Scheduler = Awaited<ReturnType<typeof createScheduler>>;
type ModelCard = ReturnType<Scheduler['newCard']>;
export type StoredCard = Omit<ModelCard, 'dueAt' | 'lastReviewAt'> & { dueAt: string; lastReviewAt: string | null };
let scheduler: Scheduler;
let schedulerPromise: Promise<void> | undefined;
export function initializeEngine() {
  return schedulerPromise ??= createScheduler().then(value => { scheduler = value; });
}

export type StudyMode = 'course' | 'review' | 'free';
export type OrderMode = 'semantic' | 'roots' | 'random';
export type Grade = 1 | 2 | 3 | 4;
export interface ReviewEvent {
  id: string; wordId: string; grade: Grade; occurredAt: string; day: string;
  roundId: string | null; role: StudyMode; deviceId: string; sequence: number;
}
export interface Round {
  id: string; index: number; mode: OrderMode; order: string[]; startedAt: string;
  status: 'active' | 'complete' | 'skipped'; finishedDay?: string;
  contentVersion?: string;
}
export interface DailyPlan { day: string; roundId: string; words: string[] }
export interface Settings { dailyTarget: number; autoAudio: boolean; showIpa: boolean; largeText: boolean }
type EditClock = Record<string,number>;
type PersonalEdits = Record<string,{note?:EditClock; bookmark?:EditClock}>;
export interface AppState {
  schema: 1; packId: string; profileId: string; deviceId: string; createdAt: string;
  settings: Settings; rounds: Round[]; plans: Record<string, DailyPlan>;
  events: ReviewEvent[]; revoked: string[]; memory: Record<string, StoredCard>;
  notes: Record<string, string>; bookmarks: string[];
  edits?: PersonalEdits;
  contentVersion?: string;
  contentUpdate?: { fromVersion: string; toVersion: string; addedWords: number; policy: 'extended-semantic' | 'finish-legacy'; dismissed: boolean };
}
export const MODE_NAMES: Record<OrderMode, string> = { semantic: '语义分块', roots: '词根与词族', random: '全量乱序' };
const iso = (date: Date) => date.toISOString();
const clone = <T>(value: T): T => structuredClone(value);
const knownWords = new Set(wordIds);
const studyDate = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' });
export function studyDay(now = new Date()) {
  const p = studyDate.formatToParts(now);
  return ['year', 'month', 'day'].map(k => p.find(x => x.type === k)!.value).join('-');
}
function hash(text: string) { let h = 2166136261; for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; }
export function shuffle<T>(input: T[], seed: string) {
  const result = [...input]; let h = hash(seed);
  const random = () => { h += 0x6D2B79F5; let t = h; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  for (let i = result.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [result[i], result[j]] = [result[j], result[i]]; }
  return result;
}
export function makeRound(profileId: string, index: number, mode: OrderMode, now: Date): Round {
  const id = `${profileId}:${index}:${mode}:${content.id}`;
  const order = mode === 'semantic' ? [...wordIds] : mode === 'roots' ? families.flatMap(f => f.words) : shuffle(wordIds, id);
  return { id, index, mode, order, startedAt: iso(now), status: 'active', contentVersion:courseVersion };
}
function upgradeContent(input: AppState): AppState {
  if(input.schema!==1 || !acceptedPackIds.includes(input.packId)) throw new Error('本地档案与当前词包不兼容，请保留数据并联系维护者。');
  if(input.packId===content.id && input.contentVersion===courseVersion) return input;
  if(!input.rounds?.length || input.rounds.some(r=>!catalogVersion(r.order))) throw new Error('旧档案的课程词目无法核对，已保留原档案。');
  if(input.events.some(e=>!knownWords.has(e.wordId))) throw new Error('旧档案含有本词包不支持的词条，已保留原档案。');
  const state=clone(input);
  state.packId=content.id; state.contentVersion=courseVersion;
  for(const round of state.rounds) round.contentVersion=catalogVersion(round.order);
  const round=currentRound(state);
  const oldVersion=round.contentVersion ?? legacyCatalog.version;
  const previousCount=round.order.length;
  let policy:'extended-semantic'|'finish-legacy'='finish-legacy';
  if(round.mode==='semantic' && round.contentVersion!==courseVersion) {
    const existing=new Set(round.order);
    round.order=[...round.order,...wordIds.filter(id=>!existing.has(id))];
    round.contentVersion=courseVersion;
    round.status=coveredWords(state).size===round.order.length ? 'complete' : 'active';
    if(round.status!=='complete') delete round.finishedDay;
    policy='extended-semantic';
  }
  state.contentUpdate={fromVersion:oldVersion,toVersion:courseVersion,addedWords:wordIds.length-previousCount,policy,dismissed:false};
  return state;
}
export function migrateState(input: AppState, now=new Date()) { return ensureDaily(input,now); }
export function createState(now = new Date(), profileId: string = crypto.randomUUID(), deviceId: string = crypto.randomUUID()): AppState {
  const s: AppState = {
    schema: 1, packId: content.id, contentVersion:courseVersion, profileId, deviceId, createdAt: iso(now),
    settings: { dailyTarget: 30, autoAudio: false, showIpa: true, largeText: false },
    rounds: [makeRound(profileId, 0, 'semantic', now)], plans: {}, events: [], revoked: [], memory: {}, notes: {}, bookmarks: [],
  };
  return ensureDaily(s, now);
}
export function currentRound(state: AppState) { return state.rounds[state.rounds.length - 1]; }
export function activeEvents(state: AppState) { const revoked = new Set(state.revoked); return state.events.filter(e => !revoked.has(e.id)); }
export function coveredWords(state: AppState, roundId = currentRound(state).id) {
  return new Set(activeEvents(state).filter(e => e.roundId === roundId).map(e => e.wordId));
}
export function dayEvents(state: AppState, now = new Date()) { const day = studyDay(now); return activeEvents(state).filter(e => e.day === day); }
export function todayCourseDone(state: AppState, now = new Date()) {
  return new Set(dayEvents(state, now).filter(e => e.roundId === currentRound(state).id).map(e => e.wordId)).size;
}
export function planKey(state: AppState, now = new Date()) { return studyDay(now) + ':' + currentRound(state).id; }
export function getPlan(state: AppState, now = new Date()): DailyPlan {
  return state.plans[planKey(state, now)] ?? { day: studyDay(now), roundId: currentRound(state).id, words: [] };
}
// Reconcile credits from other devices without issuing another day's allowance.
function buildPlan(state: AppState, now: Date, target = state.settings.dailyTarget, issued?: DailyPlan): DailyPlan {
  const round = currentRound(state), day = studyDay(now);
  const done = new Set<string>(), covered = new Set<string>();
  for (const event of activeEvents(state)) {
    if (event.roundId !== round.id) continue;
    covered.add(event.wordId);
    if (event.day === day) done.add(event.wordId);
  }
  const ordered = issued ? [...new Set([...issued.words, ...round.order])] : round.order;
  const chosen = new Set(done);
  for (const word of ordered) {
    if (chosen.size >= target) break;
    if (!covered.has(word)) chosen.add(word);
  }
  return {day, roundId:round.id, words:ordered.filter(id=>chosen.has(id))};
}
export function ensureDaily(input: AppState, now = new Date()) {
  let state = upgradeContent(input);
  let round = currentRound(state);
  const day = studyDay(now);
  const legacyRound=(round.contentVersion ?? catalogVersion(round.order))!==courseVersion;
  if (round.status === 'complete' && round.finishedDay! < day && (round.mode !== 'random' || legacyRound)) {
    state = clone(state);
    const mode = legacyRound ? 'semantic' : round.mode === 'semantic' ? 'roots' : 'random';
    state.rounds.push(makeRound(state.profileId, round.index + 1, mode, now));
    round = currentRound(state);
  }
  const key = planKey(state, now);
  if (!state.plans[key]) {
    if (state === input) state = clone(state);
    state.plans[key] = buildPlan(state, now);
  }
  return state;
}
export function courseQueue(state: AppState, now = new Date()) {
  const covered = coveredWords(state);
  return getPlan(state, now).words.filter(id => !covered.has(id));
}
export function reviewQueue(state: AppState, now = new Date()) {
  return Object.entries(state.memory).filter(([, c]) => Date.parse(c.dueAt) <= now.getTime())
    .sort((a, b) => Date.parse(a[1].dueAt) - Date.parse(b[1].dueAt) || a[0].localeCompare(b[0])).map(([id]) => id);
}
function hydrate(card: StoredCard): ModelCard {
  return { ...card, dueAt: new Date(card.dueAt), lastReviewAt: card.lastReviewAt ? new Date(card.lastReviewAt) : null } as ModelCard;
}
function storeCard(card: ModelCard): StoredCard { return JSON.parse(JSON.stringify(card)); }
function nextCard(previous: StoredCard | undefined, grade: Grade, now: Date, wordId: string) {
  if (!scheduler) throw new Error('学习引擎尚未准备好，请稍后重试。');
  const card = previous ? hydrate(previous) : { ...scheduler.newCard({ now }), cardId: wordId };
  if (card.lastReviewAt && now.getTime() < card.lastReviewAt.getTime()) throw new Error('设备时间早于上次学习时间，请检查系统时间后重试。');
  return scheduler.review({ card, grade, now }).card;
}
export function clockBehindReview(state: AppState, wordId: string, now = new Date()) {
  const last = state.memory[wordId]?.lastReviewAt;
  return !!last && Date.parse(last) > now.getTime();
}
export function previewIntervals(state: AppState, wordId: string, now = new Date()) {
  if (clockBehindReview(state,wordId,now)) return [];
  const card = state.memory[wordId] ? hydrate(state.memory[wordId]) : { ...scheduler.newCard({ now }), cardId: wordId };
  return [...scheduler.preview({ card, now })].map(p => ({ grade: p.grade as Grade, seconds: Math.max(0, (p.card.dueAt.getTime() - now.getTime()) / 1000) }));
}
export function intervalLabel(seconds: number) {
  if (seconds < 60) return '片刻后';
  if (seconds < 3600) return `${Math.round(seconds / 60)}分钟`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)}小时`;
  return `${Math.max(1, Math.round(seconds / 86400))}天`;
}
export function gradeWord(input: AppState, wordId: string, grade: Grade, role: StudyMode, now = new Date(), operationId: string = crypto.randomUUID()) {
  if (!knownWords.has(wordId) || ![1, 2, 3, 4].includes(grade)) throw new Error('无法保存这一条学习记录。');
  if (input.events.some(e => e.id === operationId)) return input;
  const state = ensureDaily(input, now);
  const round = currentRound(state);
  const covered = coveredWords(state, round.id);
  const inPlan = getPlan(state, now).words.includes(wordId);
  if (role === 'course' && (!inPlan || covered.has(wordId))) throw new Error('这个词已完成或不在今天的课程中。');
  const canCredit = role !== 'free' && round.status === 'active' && inPlan && !covered.has(wordId);
  const event: ReviewEvent = {
    id: operationId, wordId, grade, occurredAt: iso(now), day: studyDay(now),
    roundId: canCredit ? round.id : null, role, deviceId: state.deviceId,
    sequence: state.events.reduce((n,e) => e.deviceId === state.deviceId ? Math.max(n,e.sequence) : n, 0) + 1,
  };
  const card = storeCard(nextCard(state.memory[wordId], grade, now, wordId));
  const completed = round.status === 'active' && covered.size + Number(canCredit) === round.order.length;
  const rounds = completed
    ? [...state.rounds.slice(0,-1), { ...round, status: 'complete' as const, finishedDay: event.day }]
    : state.rounds;
  return {
    ...state,
    rounds,
    memory: { ...state.memory, [wordId]: card },
    events: [...state.events, event],
  };
}
function replayMemory(state: AppState) {
  state.memory = {};
  const events = activeEvents(state).sort((a, b) => Date.parse(a.occurredAt) - Date.parse(b.occurredAt) || a.sequence - b.sequence || a.deviceId.localeCompare(b.deviceId) || a.id.localeCompare(b.id));
  const coverage = new Map<string, Set<string>>(), lastDays = new Map<string, string>();
  for (const e of events) {
    state.memory[e.wordId] = storeCard(nextCard(state.memory[e.wordId], e.grade, new Date(e.occurredAt), e.wordId));
    if (e.roundId) {
      if (!coverage.has(e.roundId)) coverage.set(e.roundId, new Set());
      coverage.get(e.roundId)!.add(e.wordId);
      lastDays.set(e.roundId,e.day);
    }
  }
  for (const round of state.rounds) {
    round.status = coverage.get(round.id)?.size === round.order.length ? 'complete' : round.id === currentRound(state).id ? 'active' : 'skipped';
    if (round.status === 'complete') round.finishedDay = lastDays.get(round.id);
    else delete round.finishedDay;
  }
  return state;
}
function removeEmptyRounds(state: AppState, removed: Set<string>) {
  if (!removed.size) return;
  if (activeEvents(state).some(e=>e.roundId && removed.has(e.roundId))) return;
  state.rounds = state.rounds.filter(r=>!removed.has(r.id));
  // Keep the revoked event and its ID for deduplication, without attributing
  // credit to a round that no longer exists or may be recreated later.
  for (const e of state.events) if (e.roundId && removed.has(e.roundId)) e.roundId = null;
  for (const [key,plan] of Object.entries(state.plans)) if (removed.has(plan.roundId)) delete state.plans[key];
}
export function undoLast(input: AppState, now = new Date()) {
  const last = activeEvents(input).filter(e => e.deviceId === input.deviceId).at(-1);
  if (!last) return input;
  const state = clone(input); state.revoked.push(last.id);
  const active = currentRound(state);
  const priorRound = state.rounds.find(r => r.id === last.roundId);
  if (priorRound && priorRound.status !== 'skipped' && priorRound.id !== active.id) {
    removeEmptyRounds(state, new Set(state.rounds.filter(r=>r.index>priorRound.index).map(r=>r.id)));
  }
  const result = ensureDaily(replayMemory(state), now);
  if (last.roundId === currentRound(result).id && last.day !== studyDay(now)) {
    result.plans[planKey(result,now)] = buildPlan(result,now);
  }
  return result;
}
export function updateSettings(input: AppState, settings: Partial<Settings>, now = new Date()) {
  const state = ensureDaily(input,now);
  const target = settings.dailyTarget ?? state.settings.dailyTarget;
  if (!Number.isInteger(target) || target < 5 || target > 100) throw new Error('每日目标请设为5至100之间的整数。');
  const result = { ...state, settings: { ...state.settings, ...settings, dailyTarget: target } };
  if (target !== state.settings.dailyTarget) {
    result.plans = {...state.plans, [planKey(state,now)]: buildPlan(state,now,target)};
  }
  return result;
}
export function startRound(input: AppState, mode?: OrderMode, now = new Date()) {
  const state = clone(input), old = currentRound(state);
  if (old.status === 'active') old.status = 'skipped';
  const nextMode = mode ?? (old.mode === 'semantic' ? 'roots' : 'random');
  state.rounds.push(makeRound(state.profileId, old.index + 1, nextMode, now));
  return ensureDaily(state, now);
}
// Per-device counters keep deletion history across backup exchanges, even if
// the two device clocks disagree. Old files have no counters.
function recordEdit(state: AppState, wordId: string, field: 'note'|'bookmark') {
  const words = state.edits ??= {};
  const edits = words[wordId] ??= {};
  const clock = edits[field] ??= {};
  const value = Object.hasOwn(clock,state.deviceId) ? clock[state.deviceId] : 0;
  edits[field] = {...clock,[state.deviceId]:value+1};
}
export function toggleBookmark(input: AppState, wordId: string) {
  if (!knownWords.has(wordId)) throw new Error('找不到这个词。');
  const state = clone(input);
  state.bookmarks = state.bookmarks.includes(wordId) ? state.bookmarks.filter(x => x !== wordId) : [...state.bookmarks, wordId];
  recordEdit(state,wordId,'bookmark');
  return state;
}
export function setNote(input: AppState, wordId: string, text: string) {
  if (!knownWords.has(wordId) || text.length > 5000) throw new Error('笔记最多保存5000个字。');
  const state = clone(input);
  state.notes[wordId] = text;
  recordEdit(state,wordId,'note');
  return state;
}
function compareEdits(local: EditClock = {}, remote: EditClock = {}) {
  const clock: EditClock = {};
  let localChanged = false, remoteChanged = false;
  for (const device of new Set([...Object.keys(local),...Object.keys(remote)])) {
    const a = Object.hasOwn(local,device) ? local[device] : 0;
    const b = Object.hasOwn(remote,device) ? remote[device] : 0;
    localChanged ||= a>b;
    remoteChanged ||= a<b;
    clock[device] = Math.max(a,b);
  }
  return {clock,localChanged,remoteChanged};
}
function mergePersonal(state: AppState, backup: Backup) {
  const local = new Set(state.bookmarks), remote = new Set(backup.bookmarks);
  const ids = new Set([...remote,...Object.keys(backup.notes),...Object.keys(backup.edits ?? {})]);
  for (const id of ids) {
    const edits = state.edits?.[id], other = backup.edits?.[id];
    const note = compareEdits(edits?.note,other?.note);
    const left = state.notes[id], right = backup.notes[id];
    if (note.remoteChanged && !note.localChanged) state.notes[id] = right ?? '';
    else if (note.localChanged === note.remoteChanged && left !== right) {
      if (note.localChanged && (!left || !right)) {
        throw new Error('一台设备修改了笔记，另一台设备清空了它。请先分别导出并核对，再合并档案。');
      }
      if (left === undefined && right !== undefined) state.notes[id] = right;
      else if (left && right) {
        const separator = '\n\n从备份合并的笔记\n';
        const merged = [...new Set([...left.split(separator),...right.split(separator)])].join(separator);
        if (merged.length > 5000) throw new Error('两份笔记合并后超过5000字，已取消导入。请先导出并整理笔记。');
        state.notes[id] = merged;
      }
    }
    const bookmark = compareEdits(edits?.bookmark,other?.bookmark);
    if (bookmark.remoteChanged) {
      if (remote.has(id) && (!bookmark.localChanged || local.has(id))) local.add(id);
      else local.delete(id);
    } else if (!bookmark.localChanged && remote.has(id)) local.add(id);
    if (edits || other) {
      const words = state.edits ??= {};
      words[id] = {
        note: edits?.note || other?.note ? note.clock : undefined,
        bookmark: edits?.bookmark || other?.bookmark ? bookmark.clock : undefined,
      };
    }
  }
  state.bookmarks = [...local];
}
export function learnedWords(state: AppState) { return new Set(activeEvents(state).map(e => e.wordId)); }
export function streak(state: AppState, now = new Date()) {
  const days = new Set(activeEvents(state).map(e => e.day));
  let count = 0;
  let day = studyDay(now);
  if (!days.has(day)) day = studyDay(new Date(now.getTime() - 86400000));
  while (days.has(day)) { count++; day = studyDay(new Date(Date.parse(day + 'T04:00:00Z') - 86400000)); }
  return count;
}

const MAX_BACKUP_BYTES = 64 * 1024 * 1024;
const MAX_EVENTS = 250_000;
const MAX_ROUNDS = 1000;
export function checkBackupSize(bytes: number) {
  if (bytes > MAX_BACKUP_BYTES) throw new Error('备份超过 64 MiB，无法导入或导出。原档案仍保留，请勿删除。');
}
function checkBackupText(text: string) {
  checkBackupSize(text.length);
  // Each UTF-16 code unit encodes to at most three UTF-8 bytes.
  if (text.length > MAX_BACKUP_BYTES/3) checkBackupSize(new Blob([text]).size);
}
// Validate the count before parsing individual records. Fail on the first
// malformed item rather than accumulating thousands of detailed Zod errors.
function boundedList<T>(schema: z.ZodType<T>, max: number, min = 0) {
  return z.unknown().transform(items=>{
    if (!Array.isArray(items) || items.length < min || items.length > max) throw new Error('记录数量不正确。');
    return items.map(item=>schema.parse(item));
  });
}
const idSchema = z.string().min(1).max(250).refine(id=>id!=='__proto__');
const dateSchema = z.string().max(64).refine(x => Number.isFinite(Date.parse(x)), '日期不正确');
const daySchema = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const wordIdSchema = z.string().refine(x => wordById.has(x), '词包不兼容');
const eventSchema = z.object({
  id: idSchema, wordId: wordIdSchema, grade: z.union([z.literal(1), z.literal(2), z.literal(3), z.literal(4)]),
  occurredAt: dateSchema, day: daySchema, roundId: idSchema.nullable(), role: z.enum(['course','review','free']), deviceId: idSchema, sequence: z.number().int().positive(),
});
const roundSchema = z.object({ id: idSchema, index: z.number().int().nonnegative(), mode: z.enum(['semantic','roots','random']), order: boundedList(wordIdSchema,wordIds.length,1).refine(x => !!catalogVersion(x)), startedAt: dateSchema, status: z.enum(['active','complete','skipped']), finishedDay: daySchema.optional(),contentVersion:z.string().max(30).optional() });
const settingsSchema = z.object({ dailyTarget: z.number().int().min(5).max(100), autoAudio: z.boolean(), showIpa: z.boolean(), largeText: z.boolean() });
const clockSchema = z.record(idSchema,z.number().int().positive());
const planSchema = z.object({day:daySchema,roundId:idSchema,words:boundedList(wordIdSchema,wordIds.length)});
const backupSchema = z.object({
  format: z.literal('daily-lexicon-backup'), version: z.union([z.literal(1),z.literal(2)]), packId: z.string().refine(id=>acceptedPackIds.includes(id)), exportedAt: dateSchema,
  contentVersion:z.string().max(30).optional(), contentRevision:z.string().max(30).optional(),
  profileId: idSchema, createdAt: dateSchema, settings: settingsSchema,
  rounds: boundedList(roundSchema,MAX_ROUNDS,1), events: boundedList(eventSchema,MAX_EVENTS), revoked: boundedList(idSchema,MAX_EVENTS),
  notes: z.record(wordIdSchema, z.string().max(5000)), bookmarks: boundedList(wordIdSchema,wordIds.length),
  edits: z.record(wordIdSchema,z.object({note:clockSchema.optional(),bookmark:clockSchema.optional()})).optional(),
  plan: planSchema.optional(),
});
export type Backup = z.infer<typeof backupSchema>;
export function exportBackup(state: AppState, now = new Date()) {
  const data = validateBackup({ format: 'daily-lexicon-backup', version: 2, packId: content.id, contentVersion:courseVersion, contentRevision:content.version, exportedAt: iso(now), profileId: state.profileId, createdAt: state.createdAt,
    settings: state.settings, rounds: state.rounds, events: state.events, revoked: state.revoked, notes: state.notes, bookmarks: state.bookmarks,
    edits:state.edits, plan:state.plans[planKey(state,now)] });
  const text = JSON.stringify(data);
  checkBackupText(text);
  return text;
}
export function parseBackup(text: string): Backup {
  checkBackupText(text);
  let data: unknown;
  try { data = JSON.parse(text); } catch { throw new Error('这不是兼容的词汇日报备份，或文件已损坏。'); }
  return validateBackup(data);
}
function validateBackup(data: unknown): Backup {
  if (data && typeof data === 'object') {
    if ('events' in data && Array.isArray(data.events) && data.events.length > MAX_EVENTS) throw new Error('备份超过 25 万条学习记录，原档案仍保留。');
    if ('rounds' in data && Array.isArray(data.rounds) && data.rounds.length > MAX_ROUNDS) throw new Error('备份超过 1000 轮课程，原档案仍保留。');
  }
  let parsed: Backup;
  try { parsed = backupSchema.parse(data); } catch { throw new Error('学习档案格式不兼容，或文件已损坏。'); }
  if((parsed.version===1 && parsed.packId!==legacyCatalog.id) || (parsed.version===2 && parsed.packId!==content.id)) throw new Error('备份格式与词包版本不匹配。');
  if (parsed.contentVersion && parsed.contentVersion !== courseVersion && !historicalCatalogs.some(c=>c.version===parsed.contentVersion)) throw new Error('备份的词包范围与当前版本不兼容。');
  if(parsed.rounds.some(r=>r.contentVersion && r.contentVersion!==catalogVersion(r.order))) throw new Error('备份中的课程词包版本与词目不一致。');
  if(parsed.version===1 && parsed.rounds.some(r=>catalogVersion(r.order)!==legacyCatalog.version)) throw new Error('旧版备份含有不兼容的课程词目。');
  const ids = new Set(parsed.events.map(e => e.id));
  if (ids.size !== parsed.events.length) throw new Error('备份中含有重复的学习记录标识。');
  const revoked = new Set(parsed.revoked);
  if (revoked.size !== parsed.revoked.length || parsed.revoked.some(id=>!ids.has(id))) throw new Error('备份中的撤销记录与评分不符。');
  const rounds = new Map(parsed.rounds.map(r => [r.id, r.order.length===wordIds.length ? knownWords : new Set(r.order)]));
  if (rounds.size !== parsed.rounds.length || new Set(parsed.rounds.map(r=>r.index)).size !== parsed.rounds.length) throw new Error('备份中含有重复或分叉的课程轮次。');
  if (parsed.rounds.some((r,i) => i>0 && r.index<=parsed.rounds[i-1].index)) throw new Error('备份中的课程轮次顺序不正确。');
  for (const e of parsed.events) {
    if (e.roundId && !rounds.has(e.roundId) && revoked.has(e.id)) e.roundId = null; // older cross-round undo
    if ((e.roundId && !rounds.get(e.roundId)?.has(e.wordId)) || (e.role==='course' && !e.roundId && !revoked.has(e.id)) || (e.role==='free' && e.roundId)) {
      throw new Error('备份中的学习记录与课程轮次不匹配。');
    }
    if (studyDay(new Date(e.occurredAt)) !== e.day) throw new Error('备份中的学习日期与记录时间不一致。');
  }
  const plan = parsed.plan;
  if (plan) {
    const done = new Set(parsed.events.filter(e=>e.roundId===plan.roundId && e.day===plan.day && !revoked.has(e.id)).map(e=>e.wordId));
    const words = new Set(plan.words);
    if (plan.roundId!==parsed.rounds.at(-1)!.id || plan.day!==studyDay(new Date(parsed.exportedAt)) ||
        words.size!==plan.words.length || words.size>Math.max(parsed.settings.dailyTarget,done.size) ||
        plan.words.some(id=>!rounds.get(plan.roundId)?.has(id)) || [...done].some(id=>!words.has(id))) {
      throw new Error('备份中的当日计划与课程记录不匹配。');
    }
  }
  return parsed;
}
function mergeRounds(local: Round[], incoming: Round[], original: Round[]) {
  const rounds = new Map(local.map(r=>[r.id,r]));
  const byIndex = new Map(local.map(r=>[r.index,r.id]));
  const snapshots = new Map(original.map(r=>[r.id,r]));
  for (const next of incoming) {
    if (byIndex.has(next.index) && byIndex.get(next.index)!==next.id) {
      throw new Error('两台设备分别切换了不同课程，无法自动合并。请保留备份，在一台设备继续当前轮次。');
    }
    const current = rounds.get(next.id);
    if (!current) { rounds.set(next.id,next); continue; }
    // Compare the order actually studied on the sending device. A later
    // editorial revision may append the new words in a different order.
    const source = snapshots.get(next.id)!;
    const [short,long] = current.order.length <= source.order.length ? [current,source] : [source,current];
    const prefix = short.order.every((id,i)=>id===long.order[i]);
    const knownRevision = !prefix && current.mode==='semantic' && short.order.length===long.order.length &&
      isPublishedSemanticOrder(current.order) && isPublishedSemanticOrder(source.order);
    if (current.index!==source.index || current.mode!==source.mode ||
        (short.order.length!==long.order.length && short.mode!=='semantic') ||
        (!prefix && !knownRevision)) {
      throw new Error('同一课程轮次的词目顺序不一致，已取消导入。');
    }
    if (current.order.length < source.order.length) rounds.set(next.id,next);
  }
  return [...rounds.values()].sort((a,b)=>a.index-b.index);
}
function mergeEvents(state: AppState, incoming: AppState) {
  const events = new Map(state.events.map(e=>[e.id,e]));
  const revoked = new Set([...state.revoked,...incoming.revoked]);
  const rolledBack = new Set<string>();
  for (const event of incoming.events) {
    const local = events.get(event.id);
    if (!local) { events.set(event.id,event); continue; }
    if (local.wordId!==event.wordId || local.grade!==event.grade || local.occurredAt!==event.occurredAt ||
        local.day!==event.day || local.role!==event.role || local.deviceId!==event.deviceId || local.sequence!==event.sequence ||
        (local.roundId!==event.roundId && (!revoked.has(event.id) || (local.roundId && event.roundId)))) {
      throw new Error('同一条学习记录出现不同内容，已取消导入。');
    }
    if (local.roundId!==event.roundId) rolledBack.add((local.roundId ?? event.roundId)!);
  }
  state.events = [...events.values()].sort((a,b)=>Date.parse(a.occurredAt)-Date.parse(b.occurredAt) || a.sequence-b.sequence || a.id.localeCompare(b.id));
  state.revoked = [...revoked];
  // Do not re-open an automatically started round from a pre-undo backup.
  const reverted = new Set<string>();
  for (let i=state.rounds.length-1; i>0 && rolledBack.has(state.rounds[i].id); i--) reverted.add(state.rounds[i].id);
  removeEmptyRounds(state,reverted);
}
export function restoreBackup(input: AppState, backup: Backup, now = new Date()) {
  const day = studyDay(now);
  const source: AppState = {
    schema:1, packId:backup.packId, contentVersion:backup.contentVersion,
    profileId:backup.profileId, deviceId:input.deviceId, createdAt:backup.createdAt,
    settings:{...backup.settings}, rounds:clone(backup.rounds), events:clone(backup.events), revoked:[...backup.revoked],
    memory:{}, plans:{}, notes:{...backup.notes}, bookmarks:[...backup.bookmarks], edits:clone(backup.edits),
  };
  // Early backup formats omitted plans. Infer today's remaining quota before
  // extending a short final day of the old semantic round.
  const issued = backup.plan?.day === day ? backup.plan
    : studyDay(new Date(backup.exportedAt))===day || source.events.some(e=>e.day===day) ? buildPlan(source,now) : undefined;
  const incoming = upgradeContent(source);
  const same = input.profileId === backup.profileId;
  const state = same ? clone(upgradeContent(input)) : incoming;
  if (same) {
    state.rounds = mergeRounds(state.rounds,incoming.rounds,backup.rounds);
    mergeEvents(state,incoming);
    mergePersonal(state,backup);
  }
  replayMemory(state);
  const key = planKey(state,now), local = state.plans[key];
  const remote = issued?.roundId === currentRound(state).id ? issued : undefined;
  const target = Math.min(state.settings.dailyTarget,local?.words.length ?? Infinity,remote?.words.length ?? Infinity);
  state.plans[key] = buildPlan(state,now,target,local ?? remote);
  return ensureDaily(state,now);
}
