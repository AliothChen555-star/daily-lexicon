import { test,expect,_electron as electron,type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';

async function checkOfflineAudio(page: Page) {
  await page.getByRole('button',{name:'词库目录',exact:true}).click();
  // The app plays detached Audio objects. Observe their native ended events.
  const played=await page.evaluateHandle(()=>{
    const clips:string[]=[];
    const play=HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play=function(){
      this.addEventListener('ended',()=>{
        const url=new URL(this.currentSrc);
        if(url.protocol==='file:' && this.currentTime>0.15) clips.push(url.pathname.split('/').at(-1)!);
      },{once:true});
      return play.call(this);
    };
    return {clips,restore:()=>{ HTMLMediaElement.prototype.play=play; }};
  });
  for(const [word,file] of [['see','see.wav'],['abandon','abandon.ogg']]){
    await page.getByRole('textbox',{name:'搜索单词或中文释义'}).fill(word);
    await page.getByRole('button',{name:`朗读 ${word}`,exact:true}).click();
    await expect.poll(()=>played.evaluate(observer=>observer.clips),{timeout:10_000}).toContain(file);
  }
  await played.evaluate(observer=>observer.restore());
  await played.dispose();
  await page.getByRole('button',{name:'词汇日报首页'}).click();
}

test('Windows 离线播放 WAV 和 Ogg，关闭重开保留进度',async ({},testInfo) => {
  test.setTimeout(120000);
  const project=path.resolve('.'),profile=testInfo.outputPath('desktop-profile'); await mkdir(profile,{recursive:true});
  const launch=()=>electron.launch({
    ...(process.env.DAILY_LEXICON_PACKAGED_EXE ? {executablePath:process.env.DAILY_LEXICON_PACKAGED_EXE,args:[]} : {args:[project]}),
    env:{...process.env,DAILY_LEXICON_TEST_PROFILE:profile},
  });
  let app=await launch();
  const errors:string[]=[];
  const offlinePage=async ()=>{
    const page=await app.firstWindow();
    page.on('pageerror',e=>errors.push(e.message));
    await app.context().setOffline(true);
    await page.reload();
    return page;
  };
  try {
    let page=await offlinePage();
    await expect(page.getByRole('heading',{name:'今日三十词。'})).toBeVisible();
    await checkOfflineAudio(page);
    await page.getByRole('button',{name:'开始今日学习',exact:true}).click();
    await page.getByRole('button',{name:'翻看释义'}).click(); await page.locator('.rating.grade-3').click();
    await expect(page.getByRole('heading',{name:'look',exact:true})).toBeVisible();
    await app.close(); app=await launch(); page=await offlinePage();
    await page.getByRole('button',{name:'继续今日学习'}).click();
    await expect(page.getByRole('heading',{name:'look',exact:true})).toBeVisible();
    expect(errors).toEqual([]);
  } finally { await app.close(); }
});
