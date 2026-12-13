import fs from 'node:fs/promises';
import path from 'node:path';
import { packager } from '@electron/packager';
import { checkLicenses, projectLicenses } from './collect-licenses.mjs';
const root=path.resolve(import.meta.dirname,'..'),stage=path.join(root,'release','desktop-source');
await checkLicenses(path.join(root,'dist/licenses'));
await fs.mkdir(path.join(root,'release'),{recursive:true});
if(await fs.realpath(path.join(root,'release'))!==path.join(await fs.realpath(root),'release') || path.dirname(stage)!==path.join(root,'release')) throw new Error('Unexpected packaging directory');
const oldStage=await fs.lstat(stage).catch(error=>{if(error.code!=='ENOENT')throw error;});
if(oldStage?.isSymbolicLink())throw new Error('Packaging directory must not be a link');
await fs.rm(stage,{recursive:true,force:true});
await fs.mkdir(stage,{recursive:true});
for(const dir of ['dist','electron']) await fs.cp(path.join(root,dir),path.join(stage,dir),{recursive:true,force:true});
for(const file of ['LICENSE','README.md','THIRD_PARTY_NOTICES.md']) await fs.copyFile(path.join(root,file),path.join(stage,file));
const pkg=JSON.parse(await fs.readFile(path.join(root,'package.json'),'utf8'));
await fs.writeFile(path.join(stage,'package.json'),JSON.stringify({name:pkg.name,productName:'词汇日报',version:pkg.version,main:pkg.main,license:pkg.license,description:pkg.description},null,2));
const electron=JSON.parse(await fs.readFile(path.join(root,'node_modules/electron/package.json'),'utf8'));
const output=await packager({dir:stage,name:'词汇日报',platform:'win32',arch:'x64',electronVersion:electron.version,out:path.join(root,'release','windows'),
  asar:true,prune:false,overwrite:true,icon:path.join(root,'assets/app-icon.ico'),appCopyright:'Daily Lexicon contributors',
  win32metadata:{CompanyName:'Daily Lexicon contributors',FileDescription:'词汇日报 — 每日三十词',ProductName:'词汇日报'},
  download:{cacheRoot:process.env.ELECTRON_CACHE ?? path.join(root,'.toolchain/electron-cache')},
});
for(const dir of output) {
  // Electron owns LICENSE and LICENSES.chromium.html in the portable directory.
  await fs.copyFile(path.join(root,'README.md'),path.join(dir,'README.md'));
  for (const name of Object.keys(projectLicenses)) {
    const target=name==='GPL-3.0.txt' ? 'LICENSE.app.txt' : name;
    await fs.copyFile(path.join(stage,'dist/licenses',name),path.join(dir,target));
  }
}
console.log('Windows portable application:',output.join(', '));
