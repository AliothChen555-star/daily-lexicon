import { expect, test } from '@playwright/test';
import content from '../../src/data/content.json' with { type: 'json' };

test('词库分页后仍能搜索，并在筛选时回到首页',async ({page})=>{
  await page.goto('/#library');
  const rows=page.locator('.dictionary-row');
  const pagination=page.getByRole('navigation',{name:'词库分页'});
  const next=pagination.getByRole('button',{name:'下一页'});
  const previous=pagination.getByRole('button',{name:'上一页'});
  await expect(rows).toHaveCount(120);
  await expect(previous).toBeDisabled();
  await next.click();
  await expect(rows.first().locator('strong')).toHaveText(content.words[120].word);
  await expect(previous).toBeEnabled();
  const search=page.getByRole('textbox',{name:'搜索单词或中文释义'});
  await search.fill(content.words[0].word);
  await expect(rows.first().locator('strong')).toHaveText(content.words[0].word);
  await search.fill('');
  await expect(previous).toBeDisabled();
});


test('词根索引分页后可浏览后续词目并搜索全库',async ({page})=>{
  await page.goto('/#roots');
  const words=page.locator('.family-word-list > button');
  const order=content.families.flatMap(family=>family.words);
  const secondPageWord=content.words.find(word=>word.id===order[120])!;
  await expect(words).toHaveCount(120);
  const pager=page.getByRole('navigation',{name:'词根索引分页'});
  await pager.getByRole('button',{name:'下一页'}).click();
  await expect(words.first().locator('strong')).toHaveText(secondPageWord.word);
  const search=page.getByRole('textbox',{name:'搜索词根或单词'});
  await search.fill("coup d'état");
  await words.filter({has:page.getByText("coup d'état",{exact:true})}).click();
  await expect(page.getByRole('dialog').getByRole('heading',{name:"coup d'état",exact:true})).toBeVisible();
  await page.getByRole('button',{name:'关闭弹窗'}).click();
  await search.fill('');
  await expect(pager.getByRole('button',{name:'上一页'})).toBeDisabled();
});


test('单字母精确匹配排在分页之前，大字模式下示例的实际词形可见',async({page})=>{
  await page.setViewportSize({width:320,height:798});
  await page.goto('/#settings');
  await page.getByRole('switch',{name:'稍大的阅读文字'}).click();
  await page.getByRole('button',{name:'词库目录',exact:true}).click();
  const search=page.getByRole('textbox',{name:'搜索单词或中文释义'});
  await search.fill('F');
  await expect(page.locator('.dictionary-word strong').first()).toHaveText('f');
  await search.fill('red');
  await expect(page.locator('.dictionary-word').getByText('read',{exact:true})).toHaveCount(0);
  await search.fill('spelt');
  await expect(page.locator('.dictionary-word').getByText('spell',{exact:true})).toBeVisible();
  await search.fill('separate');
  await page.locator('.dictionary-word').first().click();
  const dialog=page.getByRole('dialog');
  await expect(dialog.locator('.example-en mark')).toHaveText(['separated','separate']);
  expect(await dialog.evaluate(node=>node.scrollWidth<=node.clientWidth)).toBe(true);
  await page.keyboard.press('Escape');
  await page.getByRole('button',{name:'词根索引',exact:true}).click();
  await page.getByRole('textbox',{name:'搜索词根或单词'}).fill('f');
  await expect(page.locator('.family-word-list > button strong').first()).toHaveText('f');
});
