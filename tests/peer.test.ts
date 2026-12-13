import { it,expect } from 'vitest';
import { parseSignal, signalFromSdp, ChunkReceiver } from '../src/peer';

const fixture = (host:string) => [
  'a=ice-ufrag:abcd', 'a=ice-pwd:abcdabcdabcdabcdabcdabcd',
  'a=fingerprint:sha-256 '+Array(32).fill('22').join(':'),
  'a=candidate:43854 1 udp 2122260223 '+host+' 34000 typ host generation 0'
].join('\r\n');

it('配对只接受本地地址、匹配的角色、有效时限及指定字段',()=>{
  for (const host of ['10.1.2.3','192.168.1.18','172.31.0.1','e555a260-69d2-4e81-a8b6-b35b421705a3.local']) {
    const key = signalFromSdp(fixture(host),'offer',10000);
    expect(parseSignal(key,'offer',12000).sdp).toContain(host);
    expect(()=>parseSignal(key,'answer',12000)).toThrow();
    expect(()=>parseSignal(key,'offer',311000)).toThrow();
  }
  for (const host of ['example.org','8.8.8.8','192.168.00.45','192.168.0.256','172.32.1.4','10.0.0.1\r\na=sendonly']) {
    expect(()=>signalFromSdp(fixture(host),'offer')).toThrow();
  }
  expect(()=>parseSignal('x'.repeat(128000),'offer')).toThrow();
});
it('接收端拒绝超限、未声明长度、空块与截断的数据',()=>{
  const incoming = new ChunkReceiver();
  expect(()=>incoming.push(new ArrayBuffer(1))).toThrow();
  expect(()=>incoming.start(64*1024*1024+1)).toThrow();
  incoming.start(5);
  expect(()=>incoming.start(1)).toThrow();
  expect(()=>incoming.push(new ArrayBuffer(0))).toThrow();
  expect(()=>incoming.push(new ArrayBuffer(6))).toThrow();
  expect(incoming.push(new TextEncoder().encode('词').buffer)).toBeUndefined();
  expect(incoming.push(new TextEncoder().encode('12').buffer)).toBe('词12');
  expect(()=>incoming.push(new ArrayBuffer(1))).toThrow();
});
