const $=selector=>document.querySelector(selector);
const statusNames={'missing':'待制作','pending':'待校审','approved':'已通过','changes-requested':'需修改','stale':'内容变化，待重审'};
let token='',axes={},offset=0,total=0,selected='',request=0,cardRequest=0,currentAudio;
function node(tag,text,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;}
function notice(message){$('#notice').textContent=message;$('#notice').classList.add('visible');}
async function api(url,options){const response=await fetch(url,options);const body=await response.json();if(!response.ok)throw new Error(body.error??'读取未完成，请重试。');return body;}

function evidenceSection(records,required){
 const section=node('section',undefined,'card-section scope-evidence');section.append(node('h3','词表依据'),node('p',required?'当前目标范围内；范围与义项仍需校审。':'当前保留为参考或扩展，不自动计入目标覆盖。','quiet'));
 if(!records.length){section.append(node('p','未在官方索引中找到直接列示，保留参考来源与范围裁定。'));return section;}
 const seen=new Set();for(const item of records){const key=item.recordId+'-'+item.slot;if(seen.has(key))continue;seen.add(key);const row=node('div',undefined,'scope-reference');const link=node('a',`书内${item.printedPage}页 / PDF${item.pdfPage}页`);link.href='https://cet.neea.edu.cn/res/Home/1704/55b02330ac17274664f06d9d3db8249d.pdf#page='+item.pdfPage;link.target='_blank';link.rel='noreferrer';row.append(link,node('span',`${item.expression} / ${item.role==='head'?'词目':'附列形式'} / ${item.grade==='cet6'?'六级':'四级'}${item.gradeBasis==='inherited-from-row'?'（随所在行推定）':''}`));if(item.expansion==='proposed')row.append(node('small','含变体机械展开，尚待裁定。','quiet'));section.append(row);}
 return section;
}
function renderScope(data){
 const box=$('#scope-summary');if(!box)return;box.replaceChildren();const official=data.officialScope,study=data.studyScope;
 if(!official||!study){box.append(node('p','当前使用隔离或参考范围。'));return;}
 box.append(node('p',`已提取官方词表${official.crossCheckedPages}页；两种文字序列逐页对齐。索引保存${official.extractedPhysicalRows}个物理词目行、${official.extractedListedCells}个附列单元格，展开为${study.officialSpellings}个去重拼写。`));
 const pending=data.pendingScopeAdjudications;
 box.append(node('p',`原书标示${official.declaredHeadwords}词目、${official.declaredListedForms}附列形式，计数口径另行保留。${pending?.normalization.length??study.normalizationCells}个变体单元、${pending?.homographs.length??study.homographSpellings}个同形拼写和${pending?.deferred.length??0}个暂缓体例待裁定；提取通过不表示义项覆盖或人工审核完成。`));
 box.append(node('p',`结合${study.basicWords}个基础参考词后，来源合并基线为${study.targetWords}个拼写。旧参考来源中${study.referenceOnlyWords}个独有词保留检索，暂不自动进入目标。`));
 for(const observation of official.sourceObservations??[]){const row=node('p',`原文观察：${observation.expression}（PDF${observation.pdfPage}页）— ${observation.note}`,'quiet');box.append(row);}
 const link=node('a','查看考试院原始大纲');link.href=official.url;link.target='_blank';link.rel='noreferrer';box.append(link);
}

async function summary(){const data=await api('/api/summary');axes=data.reviewAxes;renderScope(data);$('#summary').replaceChildren(...[[data.targetWords??data.candidateWords,'当前目标拼写'],[data.cards,`已制卡，目标内${data.targetCards??data.cards}`],[data.approvedCards,'有效校审通过'],[data.missingCards,'目标词待制作']].map(([count,label])=>{const cell=node('div');cell.append(node('strong',String(count)),node('small',label));return cell;}));$('#gates').replaceChildren(...data.checks.map(check=>{const row=node('div',undefined,'gate');row.append(node('span',check.passed?'通过':'待办'),node('strong',check.label),node('span',check.detail));return row;}));}
async function entries(){const id=++request;const data=await api('/api/entries?'+new URLSearchParams({q:$('#query').value,scope:$('#scope-filter').value,status:$('#status').value,offset:String(offset),limit:'40'}));if(id!==request)return;total=data.total;$('#result-count').textContent=`${total} 个词目，当前 ${total?offset+1:0}–${Math.min(total,offset+40)}`;$('#previous').disabled=offset===0;$('#next').disabled=offset+40>=total;$('#entries').replaceChildren(...data.entries.map(entry=>{const button=node('button',undefined,'entry');button.setAttribute('aria-pressed',String(selected===entry.key));button.append(node('strong',entry.word),node('small',`${entry.reference_level} / ${statusNames[entry.status]}`));button.addEventListener('click',()=>void select(entry,button).catch(error=>notice(error.message)));return button;}));if(!data.entries.length)$('#entries').append(node('p','没有符合条件的词目。可更换搜索词或状态。','quiet'));}
function play(path){currentAudio?.pause();currentAudio=new Audio('/'+path);currentAudio.play().catch(()=>notice('未能播放，请检查本地发音文件。'));}
function audioButton(path,label){const button=node('button',label);button.type='button';button.addEventListener('click',()=>play(path));return button;}
async function select(entry,button){
 selected=entry.key;
 const id=++cardRequest;
 currentAudio?.pause();
 $('#entries [aria-pressed="true"]')?.setAttribute('aria-pressed','false');
 button.setAttribute('aria-pressed','true');
 if(!entry.id){const box=node('div',undefined,'empty');box.append(node('h2',entry.word),node('p','这个候选词尚待制作词卡。'),node('p',`来源最低参考层级：${entry.reference_level}。完成释义、音标、搭配、双语例句、归组和发音后，再进入逐项校审。`));box.append(evidenceSection(typeof entry.evidence==='string'?JSON.parse(entry.evidence):entry.evidence??[],!!entry.required));$('#card').replaceChildren(box);return;}
 const data=await api('/api/cards/'+encodeURIComponent(entry.id));if(id!==cardRequest)return;renderCard(data);}
function renderCard(data){const {word,fingerprint}=data;const article=$('#card');article.replaceChildren();const heading=node('div',undefined,'word-heading');const title=node('h2',word.word);title.lang='en';heading.append(title,node('span',statusNames[data.status],'word-status'));const ipa=node('div',undefined,'ipa');ipa.append(node('span',word.ipa),audioButton(word.audio,'听单词'));article.append(heading,ipa,node('p',data.location.join(' / '),'location'));const definition=node('p',undefined,'definition');definition.append(node('small',word.pos),document.createTextNode(word.meaning));article.append(definition);
 const phrases=node('section',undefined,'card-section');phrases.append(node('h3','常用搭配'));for(const pair of word.phrases){const row=node('div',undefined,'pair');row.append(node('span',pair.en,'english'),node('span',pair.zh));phrases.append(row);}article.append(phrases);
 const examples=node('section',undefined,'card-section');examples.append(node('h3','双语例句与发音'));word.examples.forEach((example,index)=>{const row=node('div',undefined,'example'),en=node('div',undefined,'english');en.append(node('p',example.en),audioButton(example.audio,`听例句${index+1}`));row.append(en,node('p',example.zh));examples.append(row);});article.append(examples);
 const senses=word.additionalSenses??[],variants=word.variants??[];
 if(word.usageNote||senses.length||variants.length){
  const notes=node('section',undefined,'card-section');
  notes.append(node('h3','词形与其他义项'));
  if(word.usageNote)notes.append(node('p',word.usageNote));
  const details=node('ul');
  for(const sense of senses)details.append(node('li',[sense.pos,sense.ipa,sense.meaning,sense.note].filter(Boolean).join(' ')));
  for(const variant of variants)details.append(node('li',variant.form+' '+variant.note));
  if(details.childNodes.length)notes.append(details);
  article.append(notes);
 }
 const family=node('section',undefined,'card-section');family.append(node('h3',`${data.family.kind==='root'?'词根':data.family.kind==='family'?'词族':'独立词'} / ${data.family.label}`),node('p',data.family.note));if(word.forms.length)family.append(node('p',word.forms.join('；')));family.append(node('p',`正文来源：${word.source} / CC BY-SA 4.0`,'quiet'));article.append(family,evidenceSection(data.scope?.evidence??[],data.scope?.required??false));
 const form=node('form',undefined,'review-form');form.append(node('h3','记录本次校审'),node('p','逐项核对与校听后勾选。通过记录会绑定当前正文、分类、批次依据、模型来源和音频；其中任何一项变化都需要重审。','quiet'));const checks=node('div',undefined,'checks');for(const [key,label]of Object.entries(axes)){const input=node('input');input.type='checkbox';input.name=key;const row=node('label');row.append(input,document.createTextNode(label));checks.append(row);}form.append(checks);
 const reviewerLabel=node('label','校审署名');reviewerLabel.htmlFor='reviewer';const reviewer=node('input');reviewer.id='reviewer';reviewer.maxLength=80;reviewer.required=true;reviewer.autocomplete='off';reviewer.value=sessionStorage.getItem('lexicon-reviewer')??'';const evidenceLabel=node('label','核对依据或修改意见');evidenceLabel.htmlFor='evidence';const evidence=node('textarea');evidence.id='evidence';evidence.minLength=10;evidence.maxLength=5000;evidence.required=true;evidence.placeholder='记录核对来源、发音检查与发现的问题，至少10字。';form.append(reviewerLabel,reviewer,evidenceLabel,evidence);
 const actions=node('div',undefined,'form-actions'),approve=node('button','六项通过，保存校审','primary'),reject=node('button','记录需要修改');
 approve.type='submit';reject.type='button';
 let saving=false,attempt;
 function updateActions(){
  approve.disabled=saving||[...checks.querySelectorAll('input')].some(input=>!input.checked);
  reject.disabled=saving;
 }
 checks.addEventListener('change',updateActions);updateActions();
 actions.append(approve,reject);
 form.append(actions,node('p','提交“通过”表示署名者已完成六项核对。自动检查结果不会代替人工校审。','quiet'));article.append(form);
 async function save(decision){
  if(saving||!form.reportValidity())return;
  const payload={wordId:word.id,fingerprint,decision,reviewer:reviewer.value,evidence:evidence.value,
   previousReviewAt:data.history[0]?.reviewedAt??null,
   checks:Object.fromEntries([...checks.querySelectorAll('input')].map(input=>[input.name,input.checked]))};
  const signature=JSON.stringify(payload);
  if(attempt?.signature!==signature)attempt={signature,requestId:crypto.randomUUID()};
  const selection=cardRequest;
  saving=true;updateActions();
  let saved=false;
  try{
   await api('/api/reviews',{method:'POST',headers:{'Content-Type':'application/json','X-Lexicon-Token':token},
    body:JSON.stringify({...payload,requestId:attempt.requestId})});
   saved=true;
   sessionStorage.setItem('lexicon-reviewer',payload.reviewer);
   await Promise.all([summary(),entries()]);
   if(selection===cardRequest){
    const refreshed=await api('/api/cards/'+encodeURIComponent(word.id));
    if(selection===cardRequest)renderCard(refreshed);
   }
   notice('校审记录已保存。');
  }catch(error){
   notice(saved?'校审已保存，页面更新失败，请刷新查看。':error.message);
   if(!saved){saving=false;updateActions();}
  }
 }
 form.addEventListener('submit',event=>{event.preventDefault();void save('approved');});reject.addEventListener('click',()=>void save('changes-requested'));
 if(data.history.length){const history=node('section',undefined,'history');history.append(node('h3','校审记录'));for(const record of data.history){const row=node('div',undefined,'history-entry');row.append(node('strong',`${record.reviewer} / ${statusNames[record.decision]??record.decision}`),node('p',record.evidence),node('small',new Date(record.reviewedAt).toLocaleString('zh-CN'),'quiet'));history.append(row);}article.append(history);}}
let timer;$('#query').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{offset=0;void entries().catch(error=>notice(error.message));},180);});$('#scope-filter').addEventListener('change',()=>{offset=0;void entries().catch(error=>notice(error.message));});$('#status').addEventListener('change',()=>{offset=0;void entries().catch(error=>notice(error.message));});$('#previous').addEventListener('click',()=>{offset=Math.max(0,offset-40);void entries().catch(error=>notice(error.message));});$('#next').addEventListener('click',()=>{offset+=40;void entries().catch(error=>notice(error.message));});
try{token=(await api('/api/session')).token;await Promise.all([summary(),entries()]);}catch(error){notice(error.message);}
