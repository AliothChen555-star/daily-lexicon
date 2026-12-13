import { useState } from 'react';
import { matchesWord, content, families, familyById, topics, topicById, scenes, sceneById, concepts, conceptById, words, wordById, type Word } from './content';
import { activeEvents, courseQueue, coveredWords, currentRound, dayEvents, getPlan, intervalLabel, learnedWords, MODE_NAMES, previewIntervals, reviewQueue, streak, todayCourseDone, type AppState, type Grade, type OrderMode, type Settings, type StudyMode } from './engine';
import { Icon, WeekChart, WordBody } from './components';

type BaseProps = { state: AppState; onWord: (word: Word) => void; play: (path: string) => void };
export interface Session { mode: StudyMode; queue: string[]; initialCount: number; graded: number }
const GRADE_NAMES = { 1: '忘记了', 2: '吃力想起', 3: '记得', 4: '很熟悉' };
export function TodayPage({ state, now, begin, onWord, play, navigate, onNext }: BaseProps & { now: Date; begin: (mode: StudyMode) => void; navigate: (view: 'library' | 'roots') => void; onNext: () => void }) {
  const round = currentRound(state), covered = coveredWords(state), plan = getPlan(state,now), done = todayCourseDone(state,now);
  const due = reviewQueue(state,now).length, remaining = courseQueue(state,now).length;
  const legacyCourse=round.order.length!==words.length;
  const following=legacyCourse?`${words.length}词语义`:round.mode==='semantic'?'词根与词族':'全量乱序';
  const feature = wordById.get('dl-perspective')!;
  const topic = topicById.get(wordById.get(courseQueue(state,now)[0] ?? plan.words[0] ?? words[0].id)!.topic)!;
  return <main className="front-page">
    <div className="front-main">
      <section className="lead-story"><div className="story-kicker"><span>第 {round.index+1} 轮 / {MODE_NAMES[round.mode]}</span><span>{round.mode === 'semantic' ? topic.label : round.mode === 'roots' ? '从构词，看见关联' : '换个顺序，再见一次'}</span></div>
        <h1>今日{state.settings.dailyTarget === 30 ? '三十' : state.settings.dailyTarget}词。</h1>
        <p className="lead-copy">{round.mode === 'semantic' ? '从相近的意思出发，让零散的单词，慢慢连成一张地图。' : round.mode === 'roots' ? '循着词根和词族，把已经见过的单词，再认得深一些。' : '暂时放下线索，让每一次重逢，都成为更牢固的记忆。'}</p>
        <div className="daily-reading"><div className="daily-numbers"><strong>{String(done).padStart(2,'0')}</strong><span>/ {String(plan.words.length).padStart(2,'0')}<small>今日课程已读</small></span></div><button className="primary start-reading" disabled={!remaining} onClick={() => begin('course')}>{remaining ? done ? '继续今日学习' : '开始今日学习' : '今日课程已完成'}{remaining ? <Icon name="arrow" size={21}/> : <Icon name="check" size={21}/>}</button></div>
        <div className="reading-progress" role="progressbar" aria-label="今日课程进度" aria-valuenow={done} aria-valuemin={0} aria-valuemax={Math.max(1,plan.words.length)}><i style={{ width: `${plan.words.length ? Math.min(100,done/plan.words.length*100) : 100}%` }}/></div>
        <div className="reading-caption"><span>每日课程 {state.settings.dailyTarget} 词，复习另计</span><span>本轮 {covered.size} / {round.order.length} 词</span></div>
        {round.status === 'complete' && <div className="round-complete-note">本轮已读完。{round.mode === 'random' && !legacyCourse ? <button className="text-link" onClick={onNext}>再开一轮乱序</button> : `明天将自动进入${following}阶段。`}</div>}
      </section>
      <section className="issue-words"><div className="column-title"><h2>本期词目</h2><button className="text-link" onClick={() => navigate('library')}>查看完整词库 <Icon name="arrow" size={16}/></button></div><div className="word-teasers">{plan.words.slice(0,6).map((id,i) => { const w=wordById.get(id)!; return <button key={id} onClick={() => onWord(w)}><span className="teaser-index">{String(i+1).padStart(2,'0')}{covered.has(id) && <Icon name="check" size={13}/>}</span><span lang="en">{w.word}</span><small>{w.meaning}</small></button>; })}</div>{!plan.words.length && <p className="muted">本轮词目已全部读完。</p>}</section>
      <section className="semantic-section"><div className="column-title"><h2>沿词义，读一遍</h2><button className="text-link" onClick={()=>navigate('library')}>全部 {topics.length} 个主题 <Icon name="arrow" size={16}/></button></div><p className="section-intro">从主题走进场景，再把单词放进一个个概念里。</p><div className="topic-grid">{topics.filter(t=>['mind','function','everyday','science'].includes(t.id)).map(t => <button key={t.id} onClick={() => { sessionStorage.setItem('lexicon-topic',t.id); navigate('library'); }}><span className="topic-number">{String(topics.indexOf(t)+1).padStart(2,'0')}</span><div><h3>{t.label}</h3><p>{t.subtitle}</p><small>{t.words.filter(id => learnedWords(state).has(id)).length} / {t.words.length} 词已读</small></div><Icon name="arrow" size={19}/></button>)}</div></section>
    </div>
    <aside className="front-aside"><section className="feature-word"><div className="column-title"><h2>单词特写</h2><span className="quiet">换个视角</span></div><div className="feature-illustration"><Icon name="leaf" size={34}/><span>Words in focus</span></div><button className="feature-title" onClick={() => onWord(feature)} lang="en">perspective</button><div className="feature-pronunciation"><span>{feature.ipa}</span><button className="icon-button small" aria-label="朗读 perspective" onClick={() => play(feature.audio)}><Icon name="sound" size={17}/></button></div><p className="feature-meaning">n. 观点；视角；远景</p><blockquote lang="en">Try to see the problem from her perspective.</blockquote><p className="feature-translation">试着从她的角度看待这个问题。</p><button className="text-link" onClick={() => onWord(feature)}>展开词条 <Icon name="arrow" size={16}/></button></section>
      <section className="briefing"><div className="column-title"><h2>学习简报</h2><span className="quiet">慢慢积累</span></div><dl><div><dt>累计读过</dt><dd>{learnedWords(state).size}<small>词</small></dd></div><div><dt>连续学习</dt><dd>{streak(state,now)}<small>天</small></dd></div><div><dt>到期复习</dt><dd>{due}<small>词</small></dd></div></dl><button className="secondary review-button" disabled={!due} onClick={() => begin('review')}>{due ? '复习到期词汇' : '暂时没有到期复习'}<Icon name="arrow" size={17}/></button><WeekChart state={state} now={now}/></section>
      <section className="route-column"><h2>三遍，各有侧重</h2><ol>{(['semantic','roots','random'] as OrderMode[]).map((mode,i) => <li key={mode} className={round.mode === mode ? 'current' : ''}><span>{i+1}</span><div><h3>{MODE_NAMES[mode]}</h3><p>{['从意思认识单词','从构词串起关联','在重逢中加深记忆'][i]}</p></div></li>)}</ol><button className="text-link" onClick={() => begin('free')}>随手读十词 <Icon name="arrow" size={16}/></button><p className="small-print">自由学习也安排复习，不计入课程进度。</p></section>
    </aside>
  </main>;
}

export function StudyPage({ state, now, session, word, flipped, grading, flip, grade, begin, onWord, play, playing, onBookmark, undo, home, onNext }: BaseProps & { now: Date; session: Session | null; word?: Word; flipped: boolean; grading: boolean; flip: () => void; grade: (g: Grade) => void; begin: (mode: StudyMode) => void; playing: string; onBookmark: (id: string) => void; undo: () => void; home: () => void; onNext: () => void }) {
  const mode = session?.mode ?? 'course', due = reviewQueue(state,now).length, round = currentRound(state);
  const intervals = word ? previewIntervals(state,word.id,now) : [];
  return <main className="reading-desk"><div className="desk-top"><button className="text-link" onClick={home}><Icon name="back" size={17}/> 返回今日版</button><span>{mode === 'course' ? '今日课程' : mode === 'review' ? '到期复习' : '自由读词'}</span><button className="text-link" onClick={undo} disabled={!activeEvents(state).some(e => e.deviceId === state.deviceId)}><Icon name="undo" size={17}/> 撤销评分</button></div>
    {word ? <div className="study-layout"><aside className="desk-margin"><span>读词手记</span><strong>{String((session?.graded ?? 0)+1).padStart(2,'0')}</strong><small>/ {session?.initialCount ?? 0} 词</small><p>{topicById.get(word.topic)?.label}</p><i/ ><p className="desk-guidance">先想一想，<br/>再翻开这一页。</p><small>按空格翻卡<br/>按 1—4 自评</small></aside><article className="study-sheet"><div className="sheet-topline"><span>{word.level}参考词汇 / {topicById.get(word.topic)?.label}</span><button className="icon-button" aria-label="收藏当前单词" aria-pressed={state.bookmarks.includes(word.id)} onClick={() => onBookmark(word.id)}><Icon name="bookmark"/></button></div><h1 className="study-word" lang="en">{word.word}</h1><div className="pronunciation">{state.settings.showIpa && <span>{word.ipa}</span>}<button className={`sound-button ${playing === word.audio ? 'playing' : ''}`} onClick={() => play(word.audio)}><Icon name="sound" size={19}/> 美音朗读</button></div>
      {!flipped ? <div className="recall-area"><span className="recall-rule"/><p>这个词，你还记得吗？</p><button className="primary" onClick={flip}>翻看释义 <Icon name="book" size={19}/></button><small>电脑上也可以按 <kbd>空格</kbd></small></div> : <><WordBody word={word} play={play} onWord={onWord}/><div className="rating-area"><p>这次记得怎么样？<small>按实际感受选择，下次见面的时间会随之调整。</small></p><div className="rating-buttons">{intervals.map(({grade:g,seconds}) => <button key={g} className={`rating grade-${g}`} disabled={grading} onClick={() => grade(g)}><span><kbd>{g}</kbd>{GRADE_NAMES[g]}</span><small>{intervalLabel(seconds)}后</small></button>)}</div></div></>}
    </article></div> : <section className="reading-complete"><div className="complete-seal"><Icon name="check" size={36}/></div><p className="story-kicker">这一页的积累，已经记下。</p><h1>这一页，读完了。</h1><p>本次读了 {session?.graded ?? 0} 个词，累计读过 {learnedWords(state).size} 个不同单词。</p><p className="muted">{round.status === 'complete' ? round.order.length!==words.length ? '本轮旧版词目已读完，明天将开始新版语义轮。' : round.mode === 'random' ? '本轮词库已读完，可以再开一轮乱序。' : '本轮词库已读完，明天将自动进入下一阶段。' : '未完成的课程会按顺序保留，下一次接着读。'}</p><div className="complete-actions"><button className="primary" onClick={home}>返回今日版</button>{due > 0 && <button className="secondary" onClick={() => begin('review')}>复习到期词汇（{due}）</button>}{round.status === 'complete' && round.mode === 'random' && <button className="secondary" onClick={onNext}>再开一轮乱序</button>}</div></section>}
  </main>;
}

const INDEX_PAGE_SIZE = 120;

function IndexPagination({ label, currentPage, pageCount, onPageChange }: {
  label: string;
  currentPage: number;
  pageCount: number;
  onPageChange: (page: number) => void;
}) {
  if (pageCount <= 1) return null;
  return <nav className="catalog-pager" aria-label={label}>
    <button className="text-link" disabled={currentPage === 0} onClick={() => onPageChange(currentPage - 1)}>上一页</button>
    <span aria-live="polite">第 {currentPage + 1} / {pageCount} 页</span>
    <button className="text-link" disabled={currentPage + 1 === pageCount} onClick={() => onPageChange(currentPage + 1)}>下一页</button>
  </nav>;
}

export function LibraryPage({ state, onWord, play, onBookmark }: BaseProps & { onBookmark: (id: string) => void }) {
  const [query,setQuery] = useState('');
  const [pageIndex,setPageIndex] = useState(0);
  const [topic,setTopic] = useState(() => { const id=sessionStorage.getItem('lexicon-topic') ?? ''; sessionStorage.removeItem('lexicon-topic'); return topicById.has(id)?id:''; });
  const [scene,setScene]=useState(''),[concept,setConcept]=useState('');
  const [level,setLevel] = useState(''); const [status,setStatus] = useState('');
  const learned = learnedWords(state), search=query.trim().toLowerCase();
  const chooseTopic=(id:string)=>{setTopic(id);setScene('');setConcept('');setPageIndex(0);};
  const chooseScene=(id:string)=>{setScene(id);setConcept('');setPageIndex(0);};
  const clear=()=>{setQuery('');chooseTopic('');setLevel('');setStatus('');};
  const filtered = words.filter(w => (!topic || w.topic===topic) && (!scene || w.scene===scene) && (!concept || w.concept===concept) && (!level || w.level===level) && (!search || matchesWord(w, search)) && (!status || (status==='saved' ? state.bookmarks.includes(w.id) : status==='read' ? learned.has(w.id) : !learned.has(w.id))));
  // Preserve the course order of the remaining matches and all active filters.
  if (search) {
    const index=filtered.findIndex(word=>word.word.toLowerCase()===search);
    if (index>0) filtered.unshift(...filtered.splice(index,1));
  }
  const pageCount = Math.ceil(filtered.length / INDEX_PAGE_SIZE);
  const currentPage = Math.min(pageIndex, Math.max(0, pageCount - 1));
  const firstResult = currentPage * INDEX_PAGE_SIZE;
  const visibleWords = filtered.slice(firstResult, firstResult + INDEX_PAGE_SIZE);
  const topicScenes=scenes.filter(s=>s.topic===topic),sceneConcepts=concepts.filter(c=>c.scene===scene);
  return <main className="catalog-page"><div className="page-heading"><div><p className="story-kicker">词库目录 / 本地词库 {words.length} 词</p><h1>把词放回语境里。</h1><p>{topics.length} 个主题，{scenes.length} 个场景，{concepts.length} 个概念分块。一层一层找到单词的位置。</p></div><span className="edition-number">{words.length}<small>个词条</small></span></div>
    <div className="catalog-controls"><label className="search-field"><Icon name="search"/><input aria-label="搜索单词或中文释义" placeholder="搜索单词或中文释义" value={query} onChange={e => {setQuery(e.target.value);setPageIndex(0);}}/></label><select aria-label="词汇级别" value={level} onChange={e => {setLevel(e.target.value);setPageIndex(0);}}><option value="">全部级别</option>{['基础','四级','六级','扩展'].map(x => <option key={x}>{x}</option>)}</select><select aria-label="学习状态" value={status} onChange={e => {setStatus(e.target.value);setPageIndex(0);}}><option value="">全部状态</option><option value="saved">我的收藏</option><option value="read">已经读过</option><option value="unread">尚未读过</option></select></div>
    <div className="topic-tabs catalog-topics" aria-label="语义主题"><button className={!topic ? 'selected' : ''} aria-pressed={!topic} onClick={() => chooseTopic('')}>全部词汇</button>{topics.map(t => <button key={t.id} className={topic===t.id ? 'selected' : ''} aria-pressed={topic===t.id} onClick={() => chooseTopic(t.id)}>{t.label}</button>)}</div>
    <section className="semantic-directory" aria-label="三级语义目录">
      <div className="semantic-filter-row"><div className="directory-label"><Icon name="book" size={19}/><span>主题 / 场景 / 概念</span></div>
        <label>场景<select aria-label="学习场景" disabled={!topic} value={scene} onChange={e=>chooseScene(e.target.value)}><option value="">{topic?'全部场景':'先选择一个主题'}</option>{topicScenes.map(s=><option value={s.id} key={s.id}>{s.label}（{s.words.length}）</option>)}</select></label>
        <label>概念<select aria-label="概念分块" disabled={!scene} value={concept} onChange={e=>{setConcept(e.target.value);setPageIndex(0);}}><option value="">{scene?'全部概念':'先选择一个场景'}</option>{sceneConcepts.map(c=><option value={c.id} key={c.id}>{c.label}（{c.words.length}）</option>)}</select></label>
        {(topic||query||level||status) && <button className="text-link clear-filters" onClick={clear}>清除筛选</button>}
      </div>
      {topic && <details className="semantic-outline"><summary>展开「{topicById.get(topic)!.label}」的分块目录<span>{topicScenes.length} 个场景</span></summary><div className="outline-scenes">{topicScenes.map((s,i)=><section key={s.id}><button className={scene===s.id?'outline-scene selected':'outline-scene'} onClick={()=>chooseScene(s.id)}><span>{String(i+1).padStart(2,'0')}</span>{s.label}<small>{s.words.length} 词</small></button>{s.concepts.map(id=>{const c=conceptById.get(id)!;return <button className={concept===id?'outline-concept selected':'outline-concept'} key={id} onClick={()=>{chooseScene(s.id);setConcept(id);}}>{c.label}<span>{c.words.length}</span></button>;})}</section>)}</div></details>}
    </section>
    <div className="catalog-result-heading"><p>{topic?topicById.get(topic)!.label:'全部词汇'}{scene && <> / {sceneById.get(scene)!.label}</>}{concept && <> / {conceptById.get(concept)!.label}</>}</p><span aria-live="polite">{filtered.length} 个词条</span></div>
    <IndexPagination label="词库分页" currentPage={currentPage} pageCount={pageCount} onPageChange={setPageIndex}/>
    <div className="dictionary-list">{visibleWords.map(w => <div className="dictionary-row" key={w.id}><button className="dictionary-word" onClick={() => onWord(w)}><strong lang="en">{w.word}</strong>{state.settings.showIpa && <span>{w.ipa}</span>}</button><button className="dictionary-meaning" onClick={() => onWord(w)}><span><small>{w.pos}</small> {w.meaning}</span><small>{topicById.get(w.topic)?.label} / {conceptById.get(w.concept)?.label}</small></button><span className="level-label">{w.level}</span><div className="dictionary-tools"><button className="icon-button" aria-label={`朗读 ${w.word}`} onClick={() => play(w.audio)}><Icon name="sound" size={18}/></button><button className="icon-button" aria-label={`收藏 ${w.word}`} aria-pressed={state.bookmarks.includes(w.id)} onClick={() => onBookmark(w.id)}><Icon name="bookmark" size={18}/></button><span className={learned.has(w.id) ? 'word-status read' : 'word-status'} aria-label={learned.has(w.id) ? '已经读过' : '尚未读过'}>{learned.has(w.id) ? <Icon name="check" size={15}/> : '—'}</span></div></div>)}</div>
    {!filtered.length && <div className="empty-state"><h2>这一栏还没有词条。</h2><p>换一个关键词，或清除筛选再看看。</p><button className="secondary" onClick={clear}>清除筛选</button></div>}
  </main>;
}

export function RootsPage({ onWord }: { onWord: (word: Word) => void }) {
  const [kind, setKind] = useState('');
  const [query, setQuery] = useState('');
  const [pageIndex, setPageIndex] = useState(0);
  const search = query.trim().toLowerCase();
  const filtered = families.flatMap(family => {
    if (kind && family.kind !== kind) return [];
    const matchesFamily = !search || `${family.label} ${family.meaning}`.toLowerCase().includes(search);
    const wordIds = matchesFamily
      ? family.words
      : family.words.filter(id => wordById.get(id)!.word.toLowerCase().includes(search));
    return wordIds.length ? [{ family, wordIds }] : [];
  });

  if (search) {
    const exact=wordById.get('dl-'+search);
    if (exact) {
      const index=filtered.findIndex(group=>group.family.id===exact.family);
      if (index>=0) {
        const [group]=filtered.splice(index,1);
        filtered.unshift({family:group.family,wordIds:[exact.id,...group.wordIds.filter(id=>id!==exact.id)]});
      }
    }
  }
  const wordCount = filtered.reduce((total, group) => total + group.wordIds.length, 0);
  const pageCount = Math.ceil(wordCount / INDEX_PAGE_SIZE);
  const currentPage = Math.min(pageIndex, Math.max(0, pageCount - 1));
  const pageStart = currentPage * INDEX_PAGE_SIZE;
  const pageEnd = pageStart + INDEX_PAGE_SIZE;
  const visible: typeof filtered = [];
  let offset = 0;
  for (const { family, wordIds } of filtered) {
    const onPage = wordIds.slice(Math.max(0, pageStart - offset), pageEnd - offset);
    if (onPage.length) visible.push({ family, wordIds: onPage });
    offset += wordIds.length;
    if (offset >= pageEnd) break;
  }

  return <main className="roots-page">
    <div className="page-heading">
      <div>
        <p className="story-kicker">词根索引 / 第二遍的线索</p>
        <h1>沿着词根，重新认识。</h1>
        <p>古典词根与现代词族分别标注。每个词，都有自己的位置。</p>
      </div>
      <span className="edition-number">{families.length}<small>组线索</small></span>
    </div>
    <div className="root-controls">
      <div className="topic-tabs">
        {[['', '全部线索'], ['root', '古典词根'], ['family', '现代词族'], ['independent', '独立词条']].map(([id, title]) =>
          <button key={id} className={kind === id ? 'selected' : ''} aria-pressed={kind === id}
            onClick={() => { setKind(id); setPageIndex(0); }}>{title}</button>
        )}
      </div>
      <label className="search-field">
        <Icon name="search"/>
        <input aria-label="搜索词根或单词" placeholder="搜索词根或单词" value={query}
          onChange={event => { setQuery(event.target.value); setPageIndex(0); }}/>
      </label>
    </div>
    <IndexPagination label="词根索引分页" currentPage={currentPage} pageCount={pageCount} onPageChange={setPageIndex}/>
    <div className="root-index">
      {visible.map(({ family, wordIds }) => <section className="family-entry" key={family.id}>
        <div className="family-label">
          <small>{family.kind === 'root' ? '古典词根' : family.kind === 'family' ? '现代词族' : '独立词条'}</small>
          <h2 lang="en">{family.label}</h2>
          <p>{family.meaning}</p>
          <span>{family.words.length} 个词</span>
        </div>
        <div className="family-content">
          <p>{family.note}</p>
          <div className="family-word-list">
            {wordIds.map(id => {
              const word = wordById.get(id)!;
              return <button key={id} onClick={() => onWord(word)}>
                <strong lang="en">{word.word}</strong><span>{word.meaning}</span>
              </button>;
            })}
          </div>
        </div>
      </section>)}
    </div>
    {!filtered.length && <div className="empty-state"><p>没有找到这条线索，试试搜索单词本身。</p></div>}
  </main>;
}

export function ArchivePage({ state, now, onWord, exportProgress, importProgress, begin }: { state: AppState; now: Date; onWord: (word: Word) => void; exportProgress: () => void; importProgress: () => void; begin: (mode: StudyMode) => void }) {
  const events=activeEvents(state), history=[...events].sort((a,b) => b.occurredAt.localeCompare(a.occurredAt)).slice(0,20);
  return <main className="archive-page"><div className="page-heading"><div><p className="story-kicker">学习档案 / 每次相遇都有记录</p><h1>每一页，都算数。</h1><p>记录读过的词，也留下重新认识它们的过程。</p></div><button className="secondary" onClick={exportProgress}><Icon name="download" size={18}/> 导出学习备份</button></div><div className="archive-stats"><div><strong>{learnedWords(state).size}</strong><span>累计读过的词</span></div><div><strong>{streak(state,now)}<small>天</small></strong><span>连续学习</span></div><div><strong>{new Set(dayEvents(state,now).map(e=>e.wordId)).size}</strong><span>今天读过的词</span></div><div><strong>{events.length}</strong><span>有效评分记录</span></div></div><div className="archive-columns"><div><section className="round-history"><div className="column-title"><h2>读词的几轮旅程</h2></div>{state.rounds.map(r => <div className="round-row" key={r.id}><span>{String(r.index+1).padStart(2,'0')}</span><div><h3>{MODE_NAMES[r.mode]}</h3><p>{coveredWords(state,r.id).size} / {r.order.length} 词 · {r.status==='complete' ? '已完成' : r.status==='skipped' ? '提前切换' : '进行中'}</p></div><span className={`round-status ${r.status}`}>{r.status==='complete' ? <Icon name="check"/> : r.status==='active' ? '在读' : '已存档'}</span></div>)}</section><section className="backup-column"><h2>把积累带到另一台设备</h2><p>导出备份，再在另一台设备导入。学习记录、轮次、收藏和笔记会一起带走。目前通过文件交换学习记录。</p><button className="secondary" onClick={importProgress}><Icon name="upload" size={17}/> 导入学习备份</button></section></div><section className="recent-history"><div className="column-title"><h2>最近读过</h2><span className="quiet">最近 20 条记录</span></div>{history.length ? <div className="history-list">{history.map(e => <button key={e.id} onClick={() => onWord(wordById.get(e.wordId)!)}><strong lang="en">{wordById.get(e.wordId)!.word}</strong><span>{GRADE_NAMES[e.grade]}</span><time>{new Intl.DateTimeFormat('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'}).format(new Date(e.occurredAt))}</time></button>)}</div> : <div className="empty-state"><p>第一条学习记录，等你来写。</p><button className="text-link" onClick={() => begin('course')}>开始今日学习 <Icon name="arrow" size={17}/></button></div>}</section></div></main>;
}

export function SettingsPage({ state, onSettings, onMode, exportProgress, importProgress, transfer, hasRecovery, recover, about }: { state: AppState; onSettings: (s: Partial<Settings>) => void; onMode: (mode: OrderMode) => void; exportProgress: () => void; importProgress: () => void; transfer: () => void; hasRecovery: boolean; recover: () => void; about: () => void }) {
  return <main className="settings-page"><div className="page-heading"><div><p className="story-kicker">阅读偏好</p><h1>按自己的节奏。</h1><p>让每日的三十词，成为一件容易坚持的小事。</p></div></div><section className="settings-section"><h2>每日学习</h2><div className="setting-row"><div><h3>每日课程词数</h3><p>按课程顺序学习，到期复习另计。没读完的词次日优先安排。</p></div><select aria-label="每日课程词数" value={state.settings.dailyTarget} onChange={e => onSettings({dailyTarget:Number(e.target.value)})}>{[5,10,15,20,25,30,40,50,60,80,100].map(n => <option value={n} key={n}>{n} 词</option>)}</select></div>{([{key:'autoAudio',title:'自动朗读单词',description:'进入词卡时播放本地美音。'}, {key:'showIpa',title:'显示音标',description:'在词卡正面和词库目录中显示音标。'}, {key:'largeText',title:'稍大的阅读文字',description:'放大释义、例句和正文。'}] as const).map(({key,title,description}) => <div className="setting-row" key={key}><div><h3>{title}</h3><p>{description}</p></div><button className="paper-switch" role="switch" aria-label={title} aria-checked={state.settings[key]} onClick={() => onSettings({[key]:!state.settings[key]})}><span/>{state.settings[key] ? '开' : '关'}</button></div>)}</section><section className="settings-section"><h2>课程顺序</h2><p className="section-intro">默认按「语义 → 词根与词族 → 乱序」完整学习。每轮都会覆盖本词包全部单词，复习安排持续保留。</p><div className="order-options">{(['semantic','roots','random'] as OrderMode[]).map((mode,i) => <button key={mode} onClick={() => onMode(mode)}><span>{i+1}</span><div><h3>{MODE_NAMES[mode]}</h3><p>{['从语义关联开始一轮','按词根与词族重新排序','重新洗牌，开始完整一轮'][i]}</p></div><Icon name="arrow" size={18}/></button>)}</div></section><section className="settings-section"><h2>备份与恢复</h2><p className="section-intro">记录保存在当前设备。定期导出备份，换设备时先导入同一份档案，再交替使用。</p><div className="backup-actions"><button className="secondary" onClick={exportProgress}><Icon name="download" size={17}/> 导出备份</button><button className="secondary" onClick={importProgress}><Icon name="upload" size={17}/> 导入备份</button><button className="secondary" onClick={transfer}>局域网传送</button>{hasRecovery && <button className="text-link" onClick={recover}>恢复保留的档案</button>}</div></section><section className="settings-section content-edition"><h2>当前词包</h2><p>本地词库 {words.length} 词 · {topics.length} 个语义主题 · {families.length} 组构词线索</p><p className="muted">{content.notice}</p><button className="text-link" onClick={about}>内容来源与开源说明 <Icon name="arrow" size={17}/></button></section></main>;
}
