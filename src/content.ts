import data from './data/content.json';
import legacy from '../content/catalogs/0.1.0.json';

export interface Bilingual { en: string; zh: string; audio?: string; targets?: string[] }
export interface SpellingVariant { form: string; note: string }
export interface AdditionalSense { pos: string; meaning: string; ipa?: string; note?: string }
export interface Word {
  id: string; word: string; ipa: string; pos: string; meaning: string;
  level: string; topic: string; family: string;
  scene: string; concept: string;
  phrases: Bilingual[]; examples: Bilingual[]; forms: string[];
  variants?: SpellingVariant[]; additionalSenses?: AdditionalSense[]; usageNote?: string;
  audio: string; source: string; reviewStatus: string;
}
export interface Topic { id: string; label: string; subtitle: string; description: string; column: string; scenes: string[]; words: string[] }
export interface Scene { id: string; label: string; topic: string; concepts: string[]; words: string[] }
export interface Concept { id: string; label: string; topic: string; scene: string; words: string[] }
export interface Family { id: string; label: string; meaning: string; kind: string; note: string; words: string[]; reference: string }
export const content = data as typeof data & { words: Word[]; topics: Topic[]; scenes: Scene[]; concepts: Concept[]; families: Family[] };
export const words: Word[] = content.words;
export const topics: Topic[] = content.topics;
export const scenes: Scene[] = content.scenes;
export const concepts: Concept[] = content.concepts;
export const families: Family[] = content.families;
export const wordById = new Map(words.map(w => [w.id, w]));
export const topicById = new Map(topics.map(t => [t.id, t]));
export const familyById = new Map(families.map(f => [f.id, f]));
export const sceneById = new Map(scenes.map(s => [s.id, s]));
export const conceptById = new Map(concepts.map(c => [c.id, c]));
export const wordIds = words.map(w => w.id);
// The course range changes only when its word set changes, independently of app and editorial releases.
export const courseVersion: string = content.catalogVersion;
export const legacyCatalog = legacy;
type Catalog = { id:string; version:string; wordIds:string[]; hash:string };
const snapshots = import.meta.glob('../content/catalogs/*.json',{eager:true,import:'default'}) as Record<string,Catalog>;
export const historicalCatalogs = Object.values(snapshots).filter(snapshot=>snapshot.version!==courseVersion);
// A revision may regroup words without changing the set of course IDs.
// Only the frozen release order and the current order count as known snapshots.
export function isPublishedSemanticOrder(order: readonly string[]) {
  return [wordIds, ...Object.values(snapshots).map(s=>s.wordIds)].some(
    ids=>ids.length===order.length && ids.every((id,i)=>id===order[i])
  );
}
export const acceptedPackIds: string[] = [content.id,legacy.id];
export function catalogVersion(order: string[]) {
  if(new Set(order).size!==order.length) return undefined;
  for(const snapshot of [{version:courseVersion,wordIds},...historicalCatalogs]) {
    const expected=new Set(snapshot.wordIds);
    if(order.length===expected.size && order.every(id=>expected.has(id))) return snapshot.version;
  }
  return undefined;
}
export function assetUrl(path: string) { return new URL('./' + path, document.baseURI).href; }

// Keep spelling/meaning search separate from exact inflection lookup. Notes
// may contain IPA or examples using other words.
const searchEntries = new WeakMap<Word, { text: string; forms: Set<string> }>();
export function matchesWord(w: Word, query: string) {
  const q = query.trim().normalize('NFC').toLowerCase().replaceAll('’', "'");
  if (!q) return true;
  let entry = searchEntries.get(w);
  if (!entry) {
    const text = [w.word, w.meaning, ...(w.additionalSenses ?? []).map(s => s.meaning),
      ...(w.variants ?? []).map(v => v.form)].join('\n').normalize('NFC').toLowerCase().replaceAll('’', "'");
    const forms = new Set<string>();
    for (const note of w.forms) {
      const match = /^(?:过去式(?:[和与及]过去分词)?|过去分词|现在时|现在分词|所有格|第三人称(?:单数)?|复数|比较级|最高级|宾格|(?:形容词性|名词性)物主代词)(?:是|为)?[ ：:]*([a-z]+(?:(?:\s*(?:或|、)\s*|\s+\/\s+)[a-z]+)*)(?=$|[ \/，。、（(])/i.exec(note);
      if (match) for (const form of match[1].toLowerCase().split(/[^a-z]+/)) forms.add(form);
    }
    entry = { text, forms };
    searchEntries.set(w, entry);
  }
  return entry.text.includes(q) || entry.forms.has(q);
}
