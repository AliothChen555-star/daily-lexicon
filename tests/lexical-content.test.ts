import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { Highlight, WordBody } from '../src/components';
import { words } from '../src/content';

it('highlights complete phrases, accented words and abbreviations in examples', () => {
  const text = 'A coup d’état, a résumé and an apt. listing.';
  for (const word of ['coup d’état', 'résumé', 'apt.']) {
    expect(renderToStaticMarkup(createElement(Highlight, { text, word })))
      .toContain(`<mark>${word}</mark>`);
  }
});

it('shows supplementary lexical information only when supplied', () => {
  const word = words[0];
  const props = { play: () => {}, onWord: () => {} };
  const legacy = renderToStaticMarkup(createElement(WordBody, { ...props, word }));
  expect(legacy).not.toContain('其他拼写');
  expect(legacy).not.toContain('其他义项');
  expect(legacy).not.toContain('用法说明');

  const annotated = renderToStaticMarkup(createElement(WordBody, {
    ...props,
    word: {
      ...word,
      variants: [{ form: 'colour', note: '英式拼写。' }],
      additionalSenses: [{ pos: 'n.', meaning: '补充释义', ipa: '/æ/', note: '补充义项说明。' }],
      usageNote: '补充用法说明。',
    },
  }));
  expect(annotated).toContain('<h3>其他拼写</h3>');
  expect(annotated).toContain('<span lang="en">colour</span>');
  expect(annotated).toContain('英式拼写。');
  expect(annotated).toContain('<h3>其他义项</h3>');
  expect(annotated).toContain('补充释义');
  expect(annotated).toContain('/æ/');
  expect(annotated).toContain('补充义项说明。');
  expect(annotated).toContain('<h3>用法说明</h3>');
  expect(annotated).toContain('补充用法说明。');
});

it('highlights taught for teach without highlighting teacher', () => {
  const html=renderToStaticMarkup(createElement(Highlight, {text:'She taught a teacher.',word:'teach',targets:['taught']}));
  expect(html).toBe('She <mark>taught</mark> a teacher.');
});
it('matches secondary senses, spelling variants and exact inflected forms', async () => {
  const { matchesWord }=await import('../src/content');
  const get=(s:string)=>words.find(w=>w.word===s)!;
  expect(matchesWord(get('lead'),'铅')).toBe(true);
  expect(matchesWord(get('teach'),'taught')).toBe(true);
  expect(matchesWord(get('ice-cream'),'ice cream')).toBe(true);
  expect(matchesWord(get('lead'),'不相关的释义')).toBe(false);
});


it('finds a verb by either explicitly listed past form',async()=>{
  const { matchesWord }=await import('../src/content');
  const spell=words.find(w=>w.word==='spell')!;
  expect(matchesWord(spell,'spelled')).toBe(true);
  expect(matchesWord(spell,'spelt')).toBe(true);
  expect(matchesWord(words.find(w=>w.word==='read')!,'red')).toBe(false);
  expect(matchesWord(words.find(w=>w.word==='say')!,'sed')).toBe(false);
  expect(matchesWord(words.find(w=>w.word==='be')!,'were')).toBe(true);
});

it('finds confirmed spellings and inflections without indexing the source typo', async () => {
  const { matchesWord } = await import('../src/content');
  const get = (term: string) => words.find(w => w.word === term)!;
  for (const [head, form] of [
    ['connection', 'connexion'], ['throw', 'thrown'], ['lie', 'lain'], ['lie', 'lied'],
    ['mouse', 'mice'], ['pay', 'paid'], ['be', 'are'], ['get', 'gotten'], ['compel', 'compelled'],
  ]) {
    expect(matchesWord(get(head), form), head).toBe(true);
  }
  expect(matchesWord(get('connection'), 'connecxion')).toBe(false);
  expect(matchesWord(get('pay'), 'payed')).toBe(false);
});
