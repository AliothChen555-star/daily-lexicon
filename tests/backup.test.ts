import { beforeAll, describe, expect, it } from 'vitest';
import { wordIds } from '../src/content';
import { createState, currentRound, exportBackup, gradeWord, initializeEngine, parseBackup, restoreBackup, type ReviewEvent } from '../src/engine';

const now = new Date('2026-12-02T03:00:00Z');
const fresh = () => createState(now);
beforeAll(initializeEngine);

describe('长期学习档案的导入导出边界',()=>{
  it('兼容超过 15 MiB 的历史 JSON，并可往返超过十万条的复习档案',()=>{
    const state = fresh();
    const count = 100_001;
    const start = Date.UTC(2022,0,1,1);
    for (let i=0; i<count; i++) {
      const occurredAt = new Date(start + Math.floor(i/80)*86400_000 + i%80*60_000).toISOString();
      const event: ReviewEvent = {
        id:crypto.randomUUID(),wordId:wordIds[i%wordIds.length],role:'review',grade:3,roundId:null,
        occurredAt,day:occurredAt.slice(0,10),deviceId:state.deviceId,sequence:i+1,
      };
      state.events.push(event);
    }
    const file = exportBackup(state,now);
    const legacy = JSON.stringify({...JSON.parse(file),events:state.events.slice(0,55_000)},null,2);
    expect(Buffer.byteLength(legacy)).toBeGreaterThan(15*1024*1024);
    expect(parseBackup(legacy).events).toHaveLength(55_000);
    const restored = restoreBackup(fresh(),parseBackup(file),now);
    expect(restored.events).toHaveLength(count);
    expect(restored.events.at(-1)).toEqual(state.events.at(-1));
    expect(Object.keys(restored.memory)).toHaveLength(wordIds.length);
  },60_000);
  it('以 UTF-8 字节数限制含大量中文的文件，导出前也明确报错',()=>{
    const state = fresh();
    const note = '词'.repeat(5000);
    for (const id of wordIds.slice(0,4500)) state.notes[id] = note;
    const oversized = JSON.stringify({...JSON.parse(exportBackup(fresh(),now)),notes:state.notes});
    expect(oversized.length).toBeLessThan(64*1024*1024);
    expect(Buffer.byteLength(oversized)).toBeGreaterThan(64*1024*1024);
    expect(()=>parseBackup(oversized)).toThrow('64 MiB');
    expect(()=>exportBackup(state,now)).toThrow('64 MiB');
  },20_000);
  it('导出时拒绝不完整的轮次或损坏的笔记，避免生成无法恢复的文件',()=>{
    const state = fresh();
    currentRound(state).order.pop();
    expect(()=>exportBackup(state,now)).toThrow();
    const badNote = fresh();
    badNote.notes[wordIds[0]] = '词'.repeat(5001);
    expect(()=>exportBackup(badNote,now)).toThrow();
  });
  it('拒绝指向未知评分的撤销标识，以及无对应轮次的有效评分',()=>{
    const state = gradeWord(fresh(),wordIds[0],3,'course',now);
    const backup = JSON.parse(exportBackup(state,now));
    expect(()=>parseBackup(JSON.stringify({...backup,revoked:['fake-record']}))).toThrow();
    backup.events[0].roundId = 'lost';
    expect(()=>parseBackup(JSON.stringify(backup))).toThrow('轮次');
  });
  it('可读旧版跨轮撤销遗留的悬空引用，不能恢复已撤销的评分',()=>{
    const state = gradeWord(fresh(),wordIds[0],3,'course',now);
    const backup = JSON.parse(exportBackup(state,now));
    backup.events[0].roundId = 'rolled-back';
    backup.revoked = [backup.events[0].id];
    const restored = restoreBackup(fresh(),parseBackup(JSON.stringify(backup)),now);
    expect(restored.memory).toEqual({});
    expect(restored.events).toHaveLength(1);
    expect(restored.events[0].roundId).toBeNull();
    expect(parseBackup(exportBackup(restored,now)).revoked).toEqual(backup.revoked);
  });
});
