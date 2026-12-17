import { listPreferences, getPreference } from '../preferences/preferencesApi';
import { documentId } from '../../shared/documentId';
import { useCallback, useEffect, useRef, useState } from 'react';
import { call, MeetingReader, meetingLink, meetingList } from '../teams/MeetingMinutes';
import './space.css';

const base = '/api/my-space';
const home = '?view=space';
function roomLink(room) { return room ? home + '&room=' + encodeURIComponent(room) : home; }
function pageLink(id) { return home + '&page=' + encodeURIComponent(id); }

function useDraftGuard(active, reportRisk) {
  useEffect(() => {
    if (!active) return;
    reportRisk('저장하지 않은 내용이 있습니다. 이 화면에서 나갈까요?');
    const guard = event => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard);
    return () => { reportRisk(''); window.removeEventListener('beforeunload', guard); };
  }, [active, reportRisk]);
}

function PageEditor({ original, onSaved, reportRisk }) {
  const [title, setTitle] = useState(original.title);
  const [body, setBody] = useState(original.body);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  useDraftGuard(title !== original.title || body !== original.body, reportRisk);
  async function save(event) {
    event.preventDefault(); setBusy(true); setMessage('');
    try {
      const result = await call(base, '/pages/' + original.id, { title, body, revision: original.revision });
      setTitle(result.page.title); onSaved(result.page); setMessage('내 페이지에 저장했습니다.');
    } catch (e) { setMessage(e.message); } finally { setBusy(false); }
  }
  return <form onSubmit={save} className="space-editor">
    <h2>{original.revision ? '내 페이지 편집' : '새 페이지'}</h2>
    <label>페이지 제목<input required maxLength={120} disabled={busy} placeholder="제목을 입력하세요" value={title} onChange={e => setTitle(e.target.value)} /></label>
    <label>본문<textarea rows={13} maxLength={48000} disabled={busy} value={body} onChange={e => setBody(e.target.value)} /></label>
    <div><button className="space-primary" disabled={busy || !title.trim()}>페이지 저장</button></div>
    {message && <p role="status">{message}</p>}
  </form>;
}

const initialPolicy = { instructions: '', topic: '결정, 담당자, 기한', length: 'normal', extractiveness: 'high' };

function ImportBox({ team, basis, preset, onOpen, reportRisk }) {
  const agreed = Object.fromEntries(Object.entries(basis?.settings || {}).filter(([, x]) => x.agreed).map(([k,x]) => [k,x.value]));
  const [saved, setSaved] = useState(preset);
  const [config, setConfig] = useState(() => ({ ...initialPolicy, ...agreed }));
  const [prompts, setPrompts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [promptId, setPromptId] = useState('');
  const useDefault = !team && !promptId;
  useEffect(() => {
    let active = true;
    listPreferences().then(rows => { if (active) setPrompts(rows.filter(row => row.domain_key.startsWith('summarization'))); })
      .catch(() => { if (active) setMessage('보관함을 열지 못했습니다. 지침을 직접 입력할 수 있습니다.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  async function loadPrompt(id) {
    setBusy(true); setError(''); setMessage('');
    try {
      const item = id && id !== 'preset' && id !== 'custom' ? await getPreference(id) : null;
      if (item && !item.domain_key.startsWith('summarization')) throw new Error('요약용 프롬프트를 다시 선택해 주세요.');
      setPromptId(id);
      setConfig(id === 'preset' ? saved : { ...initialPolicy, ...item?.summary_settings?.profile, instructions: item?.prompt || '', ...agreed });
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(false);
  const lock = useRef(false);
  const retry = useRef({});
  useDraftGuard(Boolean(text.trim()) && !lock.current, reportRisk);
  function change(key, value) {
    setPromptId(team ? '' : 'custom');
    setConfig(prev => ({ ...prev, [key]: value })); setMessage('');
  }
  async function saveConfig() {
    setBusy(true); setError('');
    try {
      const result = await call(base, '/settings', config);
      setSaved(result.settings); setPromptId('preset'); setMessage('저장했습니다. 다음 회의에서도 내 회의록 기준을 선택할 수 있습니다.');
    }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function importText(source) {
    if (!source.trim() || lock.current) return;
    setText(source); setBusy(true); lock.current = true; setError('');
    const name = title.trim() || Array.from(source.trim().split(/\r?\n/)[0]).slice(0, 50).join('');
    const payload = { title: name, source, team, basis: basis?.token,
      ...(useDefault ? { summaryMode: 'default' } : { settings: config }) };
    const key = JSON.stringify(payload);
    if (retry.current.key !== key) retry.current = { key, id: documentId() };
    try {
      const result = await call(base, '/import', { ...payload, id: retry.current.id });
      setText(''); reportRisk(''); onOpen(result.ids[0]);
    } catch (e) { setError(e.message); } finally { lock.current = false; setBusy(false); }
  }
  async function pickFile(file) {
    if (!file || lock.current) return;
    if (!/\.(txt|md)$/i.test(file.name) || file.size > 192004) {
      setError('UTF-8 TXT 또는 MD 파일을 선택해 주세요. 회의 기록은 최대 48,000자입니다.'); return;
    }
    try {
      const source = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      if (!source.trim()) throw new Error('가져올 파일이 비어 있습니다.');
      if (Array.from(source).length > 48000) throw new Error('회의 기록은 최대 48,000자입니다.');
      setText(source); setError('');
      if (!title.trim()) setTitle(file.name.replace(/\.(txt|md)$/i, '').slice(0,120));
    } catch (e) { setError(e instanceof TypeError ? 'UTF-8 텍스트 파일로 다시 내보내 주세요.' : e.message); }
  }
  return <section className={'space-import' + (dragging ? ' drag-over' : '')}
    onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDragging(true); } }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false); }}
    onDrop={e => {
      if (!e.dataTransfer.types.includes('Files')) return;
      e.preventDefault(); setDragging(false);
      if (busy) return;
      if (e.dataTransfer.files.length !== 1) { setError('회의 기록 파일을 한 개씩 넣어 주세요.'); return; }
      pickFile(e.dataTransfer.files[0]);
    }}>
    <h2>회의록 가져오기</h2>
    <fieldset disabled={busy}>
      <label>제목<input value={title} maxLength={120} placeholder="회의 제목을 입력하세요. 비워두면 첫 줄을 사용합니다." onChange={e => setTitle(e.target.value)} /></label>
      <label className="space-paste">회의 원문<textarea rows={5} spellCheck={false} value={text}
        placeholder="회의 기록을 붙여넣거나 TXT, MD 파일을 여기에 놓으세요." onChange={e => setText(e.target.value)} /></label>
      <div className="space-tools"><label className="space-file">파일 선택<input type="file" accept=".txt,.md,text/plain,text/markdown" onChange={e => {
        const file = e.target.files[0]; e.target.value = ''; pickFile(file);
      }} /></label><small>{Array.from(text).length.toLocaleString()} / 48,000자 · TXT, MD</small></div>
      {!team && <div className="summary-choice">
        <label>{loading ? '요약 기준 확인 중…' : prompts.length || saved ? '저장한 요약 프롬프트를 사용할까요?' : '어떻게 요약할까요?'}
          <select aria-label="내 회의록 요약 방식" disabled={loading} value={promptId} onChange={e => loadPrompt(e.target.value)}>
            <option value="">일반 요약</option>
            {saved && <option value="preset">내가 저장한 회의록 기준</option>}
            {prompts.length > 0 && <optgroup label="내 선호 보관함">{prompts.map(p =>
              <option key={p.id} value={p.id}>{p.title}</option>)}</optgroup>}
            <option value="custom">이번 회의 기준 직접 작성</option>
          </select>
        </label>
        <small>{useDefault ? '저장한 선호를 사용하지 않고 회의 내용에 맞춰 분량을 조절합니다.' :
          '선택한 기준을 적용하되 결정과 할 일, 원문 근거는 유지합니다.'}</small>
      </div>}
      {!useDefault && <details className="import-policy" open={!team || undefined}><summary>{team ? Object.keys(agreed).length ? '팀 요약 기준' : '이번 회의 기준' : '내 요약 기준'} · {config.topic || '주요 논의'} · 확인 및 편집</summary>
        <div className="space-options">
          {team && prompts.length > 0 && !agreed.instructions && <label>내 선호 보관함에서 가져오기<select value={promptId} onChange={e => loadPrompt(e.target.value)}>
            <option value="">지침 직접 입력</option>{prompts.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>}
          <label>요약 지침<textarea rows={3} maxLength={20000} value={config.instructions} readOnly={Boolean(agreed.instructions)}
            placeholder="예시 · 일정을 바꾼 이유와 다음 회의에서 확인할 사항을 구분해 주세요."
            onChange={e => change('instructions', e.target.value)} /></label>
          <label>우선 주제<input value={config.topic} maxLength={300} readOnly={'topic' in agreed} onChange={e => change('topic', e.target.value)} /></label>
          <div className="minute-settings">
            <label>주요 논의 권장 분량<select disabled={!!agreed.length} value={config.length} onChange={e => change('length', e.target.value)}>
              <option value="short">간단히 · 1~2문장</option><option value="normal">보통 · 3~4문장</option><option value="long">자세히 · 5문장 이상</option></select></label>
            <label>표현 방식<select disabled={!!agreed.extractiveness} value={config.extractiveness} onChange={e => change('extractiveness', e.target.value)}>
              <option value="normal">다시 표현</option><option value="high">원문 표현 유지</option><option value="fully">완전한 문장 발췌</option></select></label>
          </div>
          <small>결정·담당자·기한·미결 사항은 분량에 관계없이 별도로 정리하도록 요청합니다.</small>
          {team ? <a href={'?view=minutes&team=' + encodeURIComponent(team)}>팀 기준 관리 →</a> :
            <button type="button" className="space-secondary" onClick={saveConfig}>{saved ? '내 회의록 기준 덮어쓰기' : '내 회의록 기준으로 저장'}</button>}
        </div></details>}
      <small>{team ? '원문과 적용한 지침, 요약을 이 팀에 공유합니다.' : '내 계정에만 저장됩니다.'} 원문을 저장한 뒤 AI 요약을 실행할 수 있습니다.</small>
      {Array.from(text).length > 48000 && <p role="alert">48,000자를 초과했습니다. 원문을 나눠 가져와 주세요.</p>}
      <div className="space-tools"><button type="button" className="space-primary" disabled={(!team && loading) || !text.trim() || Array.from(text).length > 48000}
        onClick={() => importText(text)}>원문 저장하고 AI 요약 준비 →</button></div>
    </fieldset>
    {(message || busy) && <p role="status">{busy ? '저장하는 중…' : message}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}

export default function PersonalSpace({ user, onTeams, reportRisk }) {
  const params = new URLSearchParams(window.location.search);
  const room = params.get('room') || '';
  const [requestedPage] = useState(params.get('page') || '');
  const [pageId, setPageId] = useState(requestedPage);
  const noteId = params.get('minutes') || '';
  const newPage = useRef(null);
  const [data, setData] = useState(null);
  const [basis, setBasis] = useState(null);
  const [notes, setNotes] = useState([]);
  const [record, setRecord] = useState(null);
  const [page, setPage] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const noteBase = room ? '/api/teams/' + encodeURIComponent(room) + '/minutes' : base + '/minutes';
  const reload = useCallback(async () => { setRecord(await call(noteBase, '/' + encodeURIComponent(noteId))); }, [noteBase, noteId]);
  useEffect(() => {
    let active = true;
    (async () => {
      const account = await call(base);
      if (!active) return;
      if (room && !account.teams.some(team => team.code === room)) throw new Error('이 팀의 회의록을 열 권한이 없습니다.');
      const archive = room ? await call(noteBase) : account;
      const list = meetingList(archive.minutes);
      const document = noteId ? await call(noteBase, '/' + encodeURIComponent(noteId)) : null;
      let edit = null;
      if (requestedPage === 'new') {
        newPage.current ??= { id: documentId(), title: '', body: '', revision: 0 };
        edit = newPage.current;
      } else if (requestedPage) { edit = (await call(base, '/pages/' + encodeURIComponent(requestedPage))).page; }
      if (active) { setData(account); setBasis(archive.basis); setNotes(list); setRecord(document); setPage(edit); setError(''); }
    })().catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [room, requestedPage, noteId, noteBase, retry]);
  const teamName = data?.teams.find(team => team.code === room)?.name;
  return <section className="personal-space" aria-label="내 공간">
    <aside className="space-sidebar">
      <a className="space-home" href={home}>내 공간</a><p>{user.username}</p>
      <h2>회의록</h2><a className={!room && !pageId ? 'chosen' : ''} href={home}>내 회의록 <span>{data && meetingList(data.minutes).length}</span></a>
      <h2>팀 회의록</h2>{data?.teams.map(team => <a className={room === team.code ? 'chosen' : ''} key={team.code} href={roomLink(team.code)}>{team.name} <span>{team.meeting_count ?? team.minutes_count}</span></a>)}
      <button className="space-side-action" onClick={onTeams}>팀 만들기 · 참여</button>
      <h2>개인 페이지</h2><a className="space-side-action" href={pageLink('new')}>＋ 새 페이지</a>
      {data?.pages.map(item => <a className={pageId === item.id ? 'chosen' : ''} href={pageLink(item.id)} key={item.id}>{item.title}</a>)}
    </aside>
    <div className="space-content">
      <div className="space-breadcrumb"><a href={home}>내 공간</a> / {pageId ? '개인 페이지' : teamName || '내 회의록'}</div>
      {error ? <p role="alert">{error} <button onClick={() => setRetry(n => n + 1)}>다시 불러오기</button></p> :
        !data ? <p role="status">내 공간을 여는 중…</p> : pageId ? page && <PageEditor original={page} reportRisk={reportRisk} onSaved={saved => {
          window.history.replaceState(null, '', pageLink(saved.id)); setPage(saved); setPageId(saved.id);
          setData(prev => ({ ...prev, pages: [saved, ...prev.pages.filter(p => p.id !== saved.id)] }));
        }} /> : noteId ? record ? <div className="team-minutes space-reader"><a href={roomLink(room)}>← 회의록 목록</a>
          <MeetingReader key={record.minute.id} space code={room} base={noteBase} doc={record.minute} summaries={record.summaries}
            initialParagraph={Number(params.get('paragraph')) || null} reload={reload} /></div> : <p role="status">회의록을 여는 중…</p> :
        <><header><h1>{teamName || '내 회의록'}</h1><p>{room ? '이 팀의 참여자가 함께 볼 수 있습니다.' : '이곳에 저장한 회의록과 개인 페이지는 나만 볼 수 있습니다.'}</p></header>
          <ImportBox team={room} basis={basis} reportRisk={reportRisk} preset={data.hasPreset ? data.settings : null} onOpen={id => window.location.assign(meetingLink(room, id))} />
          <section className="space-list"><h2>저장된 회의록</h2>
            {notes.length ? notes.map(note => <a href={meetingLink(room, note.id)} key={note.id}><strong>{note.title}</strong><time>{note.created_at.slice(0, 10)}</time></a>) :
              <p>아직 저장된 회의록이 없습니다.</p>}</section></>}
    </div>
  </section>;
}
