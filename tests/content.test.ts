import { describe,it,expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';
import pack from '../content/pack.json';
import previousBatch from '../content/batches/0.5.0.json';
import currentBatch from '../content/batches/0.6.0.json';
import { content, families, topics, scenes, concepts, words, wordIds, historicalCatalogs, sceneById, conceptById } from '../src/content';
describe('随包内容完整性',()=>{
  it('实际词数符合词包清单，所有词卡覆盖三级目录和构词分组，每卡应用完整',()=>{
    expect(words).toHaveLength(pack.expectedWords); expect(new Set(wordIds).size).toBe(words.length);
    expect(topics.flatMap(t=>t.words).sort()).toEqual([...wordIds].sort());
    expect(families.flatMap(f=>f.words).sort()).toEqual([...wordIds].sort());
    expect(scenes.flatMap(s=>s.words).sort()).toEqual([...wordIds].sort());
    expect(concepts.flatMap(c=>c.words).sort()).toEqual([...wordIds].sort());
    for(const catalog of historicalCatalogs) expect(catalog.wordIds.every(id=>wordIds.includes(id))).toBe(true);
    expect(new Set(words.map(w=>w.level))).toEqual(new Set(['基础','四级','六级','扩展']));
    for(const word of words) {
      expect(sceneById.get(word.scene)?.topic).toBe(word.topic);
      expect(conceptById.get(word.concept)?.scene).toBe(word.scene);
      expect(conceptById.get(word.concept)?.words).toContain(word.id);
      expect(word.phrases.length).toBeGreaterThanOrEqual(2); expect(word.examples).toHaveLength(2);
      expect(word.ipa.startsWith('/')).toBe(true); expect(word.meaning.length).toBeGreaterThan(0);
      expect(word.id).toBe('dl-'+word.word.toLowerCase());
      for(const pair of [...word.phrases,...word.examples]) { expect(pair.en.length).toBeGreaterThan(0); expect(pair.zh.length).toBeGreaterThan(0); }
    }
    expect(content.license).toBe('CC-BY-SA-4.0');
  });
  it.each([
    ['0.4.0', previousBatch, 630],
    ['0.5.0', currentBatch, 750],
  ] as const)('词卡批次按原课程顺序追加（旧范围 %s）',(previousVersion,batch,previousCount)=>{
    const previous=historicalCatalogs.find(catalog=>catalog.version===previousVersion)!;
    expect(previous.wordIds).toHaveLength(previousCount);
    expect(wordIds.slice(0,previousCount)).toEqual(previous.wordIds);
    const additions=batch.topics.flatMap(topic=>topic.words.split(' ').map(word=>'dl-'+word));
    expect(wordIds.slice(previousCount,previousCount+additions.length)).toEqual(additions);
  });
  it('每词三段本地音频的格式、文本、时长与SHA-256清单匹配',()=>{
    const root=path.resolve('public/audio');
    const manifest=JSON.parse(readFileSync(path.join(root,'manifest.json'),'utf8')) as {file:string;text:string;seconds:number;sha256:string}[];
    expect(manifest).toHaveLength(words.length*3); expect(new Set(manifest.map(x=>x.file)).size).toBe(words.length*3);
    const byName=new Map(manifest.map(x=>[x.file,x]));
    const reservedStems=new Set(['aux','con','nul','prn']);
    for(const word of words) {
      const wordKey=word.word.toLowerCase();
      const stem=/^[a-z]+$/.test(wordKey) && !reservedStems.has(wordKey) ? wordKey : 'x_'+Buffer.from(wordKey).toString('hex');
      const clips=[{audio:word.audio,en:word.word+'.'},...word.examples];
      const extension=path.extname(word.audio);
      expect(['.wav','.ogg']).toContain(extension);
      for(const [index,clip] of clips.entries()) {
        const name=stem+(index===0?'':'--'+index)+extension;
        expect(clip.audio).toBe('audio/'+name);
        const entry=byName.get(name)!; expect(entry).toBeDefined();
        expect(entry.text).toBe(clip.en);
        const bytes=readFileSync(path.join(root,name));
        if(extension==='.wav') {
          expect(bytes.subarray(0,4).toString()).toBe('RIFF');
          expect(bytes.subarray(8,12).toString()).toBe('WAVE');
        } else {
          expect(bytes.subarray(0,4).toString()).toBe('OggS');
          expect(bytes.subarray(28,36).toString()).toBe('OpusHead');
        }
        expect(entry.seconds).toBeGreaterThan(.15); expect(entry.seconds).toBeLessThan(30);
        expect(createHash('sha256').update(bytes).digest('hex')).toBe(entry.sha256);
      }
    }
  },120_000);
});
