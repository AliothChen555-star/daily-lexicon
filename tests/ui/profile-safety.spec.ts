import { test, expect, type Page, _electron as electron } from '@playwright/test';
import { spawn } from 'node:child_process';
import { mkdir, readFile } from 'node:fs/promises';
import path from 'node:path';

async function downloadBackup(page: Page) {
  const pending = page.waitForEvent('download');
  await page.getByRole('button',{name:'导出备份',exact:true}).click();
  return readFile(await (await pending).path(),'utf8');
}
async function selectBackup(page: Page, text: string) {
  await page.locator('input[type=file]').setInputFiles({name:'test.json',mimeType:'application/json',buffer:Buffer.from(text)});
}
async function switchSetting(page: Page, name: string) {
  const button = page.getByRole('switch',{name});
  await button.click();
  await expect(button).toHaveAttribute('aria-checked','true');
}

test('旧页面恢复前台及尝试保存时均不能覆盖另一页已写入的档案',async({page,context})=>{
  await page.goto('/#settings');
  await expect(page.getByRole('switch',{name:'自动朗读单词'})).toBeVisible();
  const second = await context.newPage();
  await second.goto('/#settings');
  await expect(second.getByRole('switch',{name:'自动朗读单词'})).toBeVisible();
  await switchSetting(page,'稍大的阅读文字');
  await second.bringToFront();
  await second.getByRole('switch',{name:'自动朗读单词'}).click();
  await expect(second.getByRole('alert')).toContainText('另一页面');
  await second.getByRole('button',{name:'重新载入档案'}).click();
  await expect(second.getByRole('switch',{name:'稍大的阅读文字'})).toHaveAttribute('aria-checked','true');
  await expect(second.getByRole('switch',{name:'自动朗读单词'})).toHaveAttribute('aria-checked','false');
});

for (const mode of ['合并冲突','写入失败']) test(`${mode}不替换上一次成功导入前的恢复副本`,async({page})=>{
  await page.goto('/#settings');
  const original = await downloadBackup(page);
  await selectBackup(page,original);
  await page.getByRole('button',{name:'确认导入'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button',{name:'学习设置'}).click();
  await switchSetting(page,'自动朗读单词');
  const data = JSON.parse(original);
  if (mode === '合并冲突') {
    const words = data.rounds[0].order;
    [words[0],words[1]] = [words[1],words[0]];
  } else {
    // Fail the main write after recovery has been staged. IndexedDB must
    // roll back both stores, even when the profile itself is well formed.
    await page.evaluate(()=>{
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function(...args) {
        if (this.name === 'state') {
          IDBObjectStore.prototype.put = put;
          throw new DOMException('模拟磁盘已满','QuotaExceededError');
        }
        return put.apply(this,args);
      };
    });
  }
  await selectBackup(page,JSON.stringify(data));
  await page.getByRole('button',{name:'确认导入'}).click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText(mode==='合并冲突'?'顺序':'模拟磁盘已满');
  await page.getByRole('button',{name:'取消',exact:true}).click();
  await page.reload();
  await expect(page.getByRole('switch',{name:'自动朗读单词'})).toHaveAttribute('aria-checked','true');
  await page.getByRole('button',{name:'恢复保留的档案'}).click();
  await page.getByRole('button',{name:'恢复旧档案'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button',{name:'学习设置'}).click();
  await expect(page.getByRole('switch',{name:'自动朗读单词'})).toHaveAttribute('aria-checked','false');
});

test('文件选择器接受超过 15 MiB 的合法备份',async({page})=>{
  await page.goto('/#settings');
  const data = await downloadBackup(page);
  await selectBackup(page,' '.repeat(15*1024*1024)+data);
  await expect(page.getByRole('dialog')).toContainText('导入学习备份');
});

test('系统时间回拨后暂停评分并给出校时提示，恢复时间后可以继续',async({page})=>{
  const now = new Date('2026-12-02T04:00:00Z');
  await page.clock.setFixedTime(now);
  await page.goto('/');
  await page.getByRole('button',{name:'开始今日学习',exact:true}).click();
  await page.getByRole('button',{name:'翻看释义'}).click();
  await page.locator('.rating.grade-3').click();
  await expect(page.getByRole('heading',{name:'look',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'学习设置'}).click();
  await page.locator('.order-options>button').first().click();
  await page.getByRole('button',{name:'开始新一轮',exact:true}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.clock.setFixedTime(new Date(+now-8640000));
  await page.reload();
  await page.getByRole('button',{name:'开始今日学习',exact:true}).click();
  await page.getByRole('button',{name:'翻看释义'}).click();
  await expect(page.getByRole('alert')).toContainText('系统时间');
  await expect(page.locator('.rating.grade-3')).toHaveCount(0);
  await page.clock.setFixedTime(new Date(+now+60000));
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('.rating.grade-3')).toBeEnabled();
});

test('同一 Windows 档案重复启动时第二进程退出，原窗口可继续使用',async({},testInfo)=>{
  test.setTimeout(60000);
  const profile = testInfo.outputPath('second-instance-profile');
  await mkdir(profile,{recursive:true});
  const executablePath = process.env.DAILY_LEXICON_PACKAGED_EXE ?? path.resolve('node_modules/electron/dist/electron.exe');
  const args = process.env.DAILY_LEXICON_PACKAGED_EXE ? [] : [path.resolve('.')];
  const env = {...process.env,DAILY_LEXICON_TEST_PROFILE:profile};
  const first = await electron.launch({executablePath,args,env});
  try {
    const page = await first.firstWindow();
    const second = spawn(executablePath,args,{env,windowsHide:true,stdio:'ignore'});
    try {
      await expect.poll(()=>second.exitCode,{timeout:10000}).toBe(0);
      await expect(page.getByRole('button',{name:'开始今日学习',exact:true})).toBeVisible();
      expect(first.windows()).toHaveLength(1);
    } finally { if (second.exitCode === null) second.kill(); }
  } finally { await first.close(); }
});
