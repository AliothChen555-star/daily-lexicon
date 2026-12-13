import content from '../../src/data/content.json' with {type:'json'};
import pkg from '../../package.json' with {type:'json'};
import { test,expect,_electron as electron,type Page } from '@playwright/test';
import { mkdir,realpath } from 'node:fs/promises';

// Project releases progress from dev.N to rc.N to stable for each numeric version.
function releaseLabel(version:string) {
  const label=version.split('+')[0];
  return label.includes('-') ? label : `${label}-stable`;
}

test('实际Windows旧程序写入后，新程序在同一档案续学并保留收藏笔记',async ({},testInfo)=>{
  const oldExe=process.env.DAILY_LEXICON_OLD_EXE;
  const newExe=process.env.DAILY_LEXICON_PACKAGED_EXE;
  test.skip(!oldExe || !newExe,'升级验证需要同时提供真实的旧版和新版 Windows 程序');
  test.setTimeout(120000);
  const previous=await realpath(oldExe!);
  const current=await realpath(newExe!);
  expect(previous).not.toBe(current);
  const profile=testInfo.outputPath('native-upgrade-profile');await mkdir(profile,{recursive:true});
  const env={...process.env,DAILY_LEXICON_TEST_PROFILE:profile};
  const useRelease=async <T>(executablePath:string, exercise:(page:Page, version:string)=>Promise<T>)=>{
    const app=await electron.launch({executablePath,args:[],env,timeout:30_000});
    try {
      const page=await app.firstWindow();
      const info=await app.evaluate(({app})=>({
        packaged:app.isPackaged,version:app.getVersion(),profile:app.getPath('userData'),
      }));
      expect(info.packaged).toBe(true);
      expect(await realpath(info.profile)).toBe(await realpath(profile));
      return await exercise(page,info.version);
    } finally { await app.close(); }
  };
  const oldCount=await useRelease(previous,async (page,previousVersion)=>{
    const order=releaseLabel(previousVersion).localeCompare(releaseLabel(pkg.version),'en',{numeric:true});
    expect(order,`升级方向有误 ${previousVersion} → ${pkg.version}`).toBeLessThan(0);
    const count=Number((await page.locator('.issue-block').innerText()).match(/(\d+)\s*词/)?.[1]);
    expect(count).toBeGreaterThan(0);
    expect(count).toBeLessThanOrEqual(content.words.length);
    await page.getByRole('button',{name:'开始今日学习',exact:true}).click();
    await page.getByRole('button',{name:'收藏当前单词'}).click();
    await page.getByRole('button',{name:'翻看释义'}).click();await page.locator('.rating.grade-3').click();
    await expect(page.getByRole('heading',{name:'look',exact:true})).toBeVisible();
    await page.getByRole('button',{name:'词库目录',exact:true}).click();
    await page.getByRole('textbox',{name:'搜索单词或中文释义'}).fill('see');
    await page.locator('.dictionary-word').getByText('see',{exact:true}).click();
    await page.getByRole('textbox',{name:'我的笔记'}).fill('实际旧版程序保存的升级测试笔记');
    await page.getByRole('button',{name:'保存笔记',exact:true}).click();await expect(page.getByRole('status')).toContainText('笔记已保存');
    return count;
  });
  await useRelease(current,async (page,currentVersion)=>{
    expect(currentVersion).toBe(pkg.version);
    await expect(page.getByRole('button',{name:`关于本刊 · v${currentVersion}`,exact:true})).toBeVisible();
    await expect(page.locator('.issue-block')).toContainText(`${content.words.length} 词`);
    if(oldCount===content.words.length) await expect(page.getByLabel('词包升级说明',{exact:true})).toHaveCount(0);
    else await expect(page.getByLabel('词包升级说明',{exact:true})).toContainText(`增补 ${content.words.length-oldCount} 词`);
    await expect(page.getByRole('progressbar')).toHaveAttribute('aria-valuenow','1');
    await expect(page.getByRole('progressbar')).toHaveAttribute('aria-valuemax','30');
    await expect(page.getByText(`本轮 1 / ${content.words.length} 词`,{exact:true})).toBeVisible();
    await page.getByRole('button',{name:'继续今日学习'}).click();await expect(page.getByRole('heading',{name:'look',exact:true})).toBeVisible();
    await page.getByRole('button',{name:'词库目录',exact:true}).click();await page.getByRole('combobox',{name:'学习状态'}).selectOption('saved');
    await expect(page.locator('.dictionary-row')).toHaveCount(1);
    await page.locator('.dictionary-word').getByText('see',{exact:true}).click();
    await expect(page.getByRole('textbox',{name:'我的笔记'})).toHaveValue('实际旧版程序保存的升级测试笔记');
  });
});
