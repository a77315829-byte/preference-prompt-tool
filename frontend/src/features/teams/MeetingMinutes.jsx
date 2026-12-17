import MeetingAI from './MeetingAI';
import { documentId } from '../../shared/documentId';
import { useEffect, useId, useRef, useState } from 'react';
import './meetingMinutes.css';

const lengths = { short: '1~2문장', normal: '3~4문장', long: '5문장 이상' };
const wordings = { normal: '다시 표현', high: '원문 표현 유지', fully: '완전한 문장 그대로 발췌' };
const choices = { expand: '분량 늘리기', shorten: '분량 줄이기', rephrase: '재서술 허용', keep_limits: '일부 생략 허용' };

function requestKey(ids, policy) {
  return JSON.stringify([[...ids].sort(), policy]);
}

export async function call(base, path = '', body) {
  const response = await fetch(base + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error || '회의록을 열 수 없습니다.'), { status: response.status });
  return data;
}

function NoteForm({ basis, onSave, busy }) {
  const [id] = useState(() => documentId());
  const [title, setTitle] = useState('');
  const [url, setUrl] = useState('');
  const [source, setSource] = useState('');
  const [edits, setEdits] = useState({});
  const [topic, setTopic] = useState(null);
  const hasTeamSettings = Object.keys(basis.settings).length > 0;
  function setting(axis) {
    return edits[axis] ?? (basis.settings[axis]?.agreed ? basis.settings[axis].value : '');
  }
  const profile = { length: setting('length'), extractiveness: setting('extractiveness'), topic: topic ?? (setting('topic') || '') };
  return <form className="minute-form" onSubmit={e => {
    e.preventDefault();
    onSave({ id, title, url, source, basis: basis.token, profile });
  }}>
    <h4>{hasTeamSettings ? '팀 기준으로 새 회의록 작성' : '새 팀 회의록 작성'}</h4>
    <label>회의록 제목<input required maxLength={120} value={title} onChange={e => setTitle(e.target.value)} /></label>
    <label>출처 웹 주소 (선택)<input type="url" maxLength={2048} placeholder="https://…" value={url} onChange={e => setUrl(e.target.value)} /></label>
    <div className="minute-settings">{[['length', '분량', lengths], ['extractiveness', '표현 방식', wordings]].map(([axis, name, options]) => {
      const team = basis.settings[axis];
      return <label key={axis}>{name} · {team?.agreed ? `팀 기준: ${options[team.value]}` : hasTeamSettings ? '팀 미합의' : '이번 회의에서 선택'}
        <select required value={setting(axis)} onChange={e => setEdits({ ...edits, [axis]: e.target.value })}>
          <option value="">이번 회의 기준 선택</option>
          {Object.entries(options).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>;
    })}</div>
    <label>이번 요약의 초점 (선택)<input value={profile.topic} maxLength={300} onChange={e => setTopic(e.target.value)} /></label>
    <label>회의 원문<textarea required rows={7} value={source} onChange={e => setSource(e.target.value)}
      placeholder="줄을 바꿔 문단을 구분하세요. 꼭 남길 문장은 마침표 등으로 끝내세요." /></label>
    <p className="ws-help">현재 팀원과 공유할 원문을 저장합니다. 이 사본과 문단 번호는 고정되며, 변경한 분량·표현은 이번 회의에만 적용됩니다.</p>
    <button className="prompt-copy-button" disabled={busy || !source.trim() || !title.trim() || !profile.length || !profile.extractiveness}>팀 회의록에 저장</button>
  </form>;
}

function BasisForm({ basis, busy, onSave }) {
  const [instructions, setInstructions] = useState(basis.settings.instructions?.value || '');
  const [length, setLength] = useState(basis.settings.length?.value || '');
  const [wording, setWording] = useState(basis.settings.extractiveness?.value || '');
  const [topic, setTopic] = useState(basis.settings.topic?.value || '');
  return <form className="minute-form" onSubmit={event => {
    event.preventDefault();
    onSave({ basis: basis.token, instructions, profile: { length, extractiveness: wording, topic } });
  }}>
    <p className="ws-help">새로 가져오는 회의록에 이 기준을 우선 적용합니다. 이미 저장된 회의록과 팀의 예시 비교 결과는 그대로 유지됩니다.</p>
    <div className="minute-settings">
      <label>팀 기본 분량<select required value={length} onChange={event => setLength(event.target.value)}>
        <option value="">분량 선택</option>{Object.entries(lengths).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>팀 기본 표현 방식<select required value={wording} onChange={event => setWording(event.target.value)}>
        <option value="">표현 방식 선택</option>{Object.entries(wordings).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
    </div>
    <label>팀 기본 요약 초점 (선택)<input value={topic} maxLength={300} onChange={event => setTopic(event.target.value)} /></label>
    <label>팀 공통 요약 지침 (선택)<textarea maxLength={20000} rows={3} value={instructions} onChange={e => setInstructions(e.target.value)}
      placeholder="예시 · 변경 전 일정과 확정된 일정을 구분하고 미결 사항은 따로 모아 주세요." /></label>
    <button type="submit" className="prompt-copy-button" disabled={busy || !length || !wording}>팀 요약 기준 저장</button>
  </form>;
}

export function meetingLink(code, id, paragraph) {
  const params = new URLSearchParams({ view: 'space', minutes: id });
  if (code) params.set('room', code);
  if (paragraph) params.set('paragraph', String(paragraph));
  return '?' + params + (paragraph ? '#meeting-evidence' : '');
}

export function meetingList(rows) {
  return rows.filter(row => !row.first_id || row.id === row.first_id)
    .map(row => row.first_id ? { ...row, title: row.title.replace(/ \(1\/\d+\)$/, '') } : row);
}

function SavedReferences({ text, doc, code, preview = false, locate }) {
  const parts = text.split(/(\[근거\s*\d+\])/g);
  return parts.map((piece, i) => {
    // Only the last line before a citation belongs to its link.
    if (i % 2 === 0) {
      if (i === parts.length - 1) return piece;
      return piece.slice(0, piece.lastIndexOf('\n') + 1);
    }
    const n = Number(piece.match(/\d+/)[0]);
    const tail = parts[i - 1].split('\n').pop();
    if (n < 1 || n > doc.paragraphs.length) {
      return <span key={i}>{tail}<span className="minute-invalid">[{n}] (없는 문단)</span></span>;
    }
    // A group of references at the end cannot identify which sentence each supports.
    const grouped = parts[i + 1]?.trim() === '' && i + 2 < parts.length;
    const label = grouped ? '' : tail.trim();
    const props = {
      className: locate ? 'meeting-cite' : 'source-link',
      title: doc.paragraphs[n - 1].text.slice(0, 120),
      'aria-label': (label || '추가') + ' 원문 문단 ' + n + ' 보기' + (preview && !locate ? ' (새 탭)' : ''),
    };
    const content = label || <sup>[{n}]</sup>;
    return <span key={i}>{grouped ? tail : tail.slice(0, tail.length - tail.trimStart().length)}{locate
      ? <button type="button" {...props} onClick={() => locate(n)}>{content}</button>
      : <a {...props} href={meetingLink(code, doc.id, n)} target={preview ? '_blank' : undefined} rel="noreferrer">{content}</a>}</span>;
  });
}

function MeetingSource({ base, doc }) {
  const grouped = doc.parts?.length > 1;
  const [full, setFull] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);

  async function readAll() {
    const current = ++request.current;
    setBusy(true); setError('');
    try {
      const parts = await Promise.all(doc.parts.map(id => id === doc.id ? doc.source :
        call(base, '/' + encodeURIComponent(id)).then(({ minute }) => minute.source)));
      if (current === request.current) setFull(parts.join(''));
    } catch (e) {
      if (current === request.current) setError(e.message);
    } finally {
      if (current === request.current) setBusy(false);
    }
  }

  return <details className="minute-full-source" onToggle={event => {
    if (event.currentTarget.open && grouped && full === null && !busy && !error) void readAll();
  }}>
    <summary>원문 전체 보기</summary>
    {busy && <p role="status">원문 구간을 불러오는 중…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" className="ws-small-button" onClick={readAll}>원문 다시 불러오기</button></div>}
    {(!grouped || full !== null) && <pre className="minute-text" aria-label="전체 회의록 원문">{grouped ? full : doc.source}</pre>}
  </details>;
}

export function MeetingReader({ base, code, doc, summaries, reload, initialParagraph, space = false }) {
  const [selected, setSelected] = useState([]);
  const [contract, setContract] = useState(null);
  const [resolution, setResolution] = useState(null);
  const [summary, setSummary] = useState('');
  const [summaryKey, setSummaryKey] = useState('');
  const [paragraph, setParagraph] = useState(initialParagraph || null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const ticket = useRef(0);
  const evidence = useRef(null);
  const heading = useId();
  useEffect(() => () => { ticket.current += 1; }, []);
  useEffect(() => {
    if (space && initialParagraph) evidence.current?.focus();
  }, [initialParagraph, space]);
  const root = base + '/' + doc.id;
  const source = doc.paragraphs.find(p => p.number === paragraph);
  const currentKey = requestKey(selected, resolution);
  function toggle(id) {
    setSelected(selected.includes(id) ? selected.filter(v => v !== id) : [...selected, id]);
    setContract(null); setResolution(null); setNotice('');
  }
  async function inspect(ids, policy, imported) {
    const current = ++ticket.current;
    setBusy(true); setNotice(''); setContract(null); setResolution(policy);
    try {
      const result = await call(root, '/request', { selected: ids, resolution: policy });
      if (current === ticket.current) {
        setContract(result);
        if (imported !== undefined) {
          setSummary(imported); setSummaryKey(requestKey(ids, policy));
        }
      }
    } catch (e) { if (current === ticket.current) setNotice(e.message); }
    finally { if (current === ticket.current) setBusy(false); }
  }
  async function saveSummary() {
    setBusy(true); setNotice('');
    try {
      await call(root, '/summaries', { selected, resolution, text: summary });
      await reload(); setNotice(code ? '팀 회의록에 요약을 저장했습니다.' : '내 회의록에 요약을 저장했습니다.');
    } catch (e) { setNotice(e.message); } finally { setBusy(false); }
  }
  function locate(number) {
    setParagraph(number);
    requestAnimationFrame(() => evidence.current?.focus());
  }
  const permalink = new URL(space ? meetingLink(code, doc.id, paragraph) : window.location.href, window.location.href);
  if (!space) {
    permalink.search = new URLSearchParams({ team: code, minutes: doc.id, paragraph: String(paragraph) });
    permalink.hash = '';
  }
  const hasCitation = /\[근거\s*\d+\]/.test(summary);
  return <article className="minute-reader">
    <h4>{doc.parts?.length > 1 ? doc.title.replace(/ \(\d+\/\d+\)$/, '') : doc.title}</h4>
    {space && <div className="minute-parts"><a href={meetingLink(code, doc.id)}>저장된 회의록 링크</a>
      <button type="button" className="ws-small-button" onClick={async () => {
        try { await navigator.clipboard.writeText(new URL(meetingLink(code, doc.id), window.location.href).href); setNotice('회의록 링크를 복사했습니다.'); }
        catch { setNotice('저장된 회의록 링크에서 주소를 복사해 주세요.'); }
      }}>링크 복사</button></div>}
    <p className="ws-help">{doc.summary_mode === 'default' ? '일반 요약 · 회의 내용에 따라 분량 자동 조절' :
      <>주요 논의 권장 분량 · {lengths[doc.profile.length]} · {wordings[doc.profile.extractiveness]}{doc.profile.topic && ' · ' + doc.profile.topic}</>}</p>

    {doc.instructions && <details><summary>적용한 요약 지침 보기</summary><p className="minute-text">{doc.instructions}</p></details>}
    <MeetingAI doc={doc} code={code} call={call} reload={reload} />
    {!doc.ai_summary && <MeetingSource key={doc.id} base={base} doc={doc} />}
    {doc.url && <a href={doc.url} target="_blank" rel="noopener noreferrer">출처 사이트 열기</a>}
    {doc.excerpt && !doc.ai_summary && <details className="minute-auto"><summary>이전에 저장한 원문 발췌 보기</summary>
      <p className="ws-help">저장한 분량과 우선 주제에 따라 원문에서 골랐습니다.</p>
      <ul>{doc.excerpt.map((item, index) => <li key={index}><a className="source-link" href={meetingLink(code, doc.id, item.paragraph)}>{item.text}</a></li>)}</ul></details>}
    {space && summaries[0] && <section className="minute-auto"><h5>최근 저장한 요약</h5>
      <p className="minute-text"><SavedReferences text={summaries[0].text} doc={doc} code={code} /></p></section>}
    <details className="manual-minutes" open={initialParagraph ? true : undefined}><summary>직접 프롬프트 만들기 · 외부 요약 저장</summary>
    {doc.parts?.length > 1 && <nav className="minute-parts" aria-label="회의록 구간">{doc.parts.map((id, i) =>
      <a key={id} href={meetingLink(code, id)} aria-current={id === doc.id ? 'page' : undefined}>{i + 1}구간</a>)}</nav>}
    <fieldset disabled={busy}><legend>원문에서 꼭 남길 문장 선택 ({selected.length}/8)</legend>
      {doc.paragraphs.map(p => <details key={p.number} open={doc.paragraphs.length <= 4 || undefined}>
        <summary>문단 {p.number} · {p.text.slice(0, 65)}</summary>
        <p className="minute-text">{p.text}</p>
        {p.sentences.map(s => <label className="minute-pin" key={s.id}><input type="checkbox"
          checked={selected.includes(s.id)} disabled={!selected.includes(s.id) && selected.length >= 8}
          onChange={() => toggle(s.id)} />{s.text}</label>)}
        {!p.sentences.length && <small>이 문단은 인용할 수 있습니다. 필수 선택은 완전한 문장에 제공됩니다.</small>}
      </details>)}
    </fieldset>
    <button type="button" className="prompt-copy-button" disabled={busy} onClick={() => inspect(selected, null)}>조건 확인하고 프롬프트 만들기</button>
    {contract?.status === 'needs_resolution' && <div role="status"><p>{contract.conflict.message}</p>
      {contract.available_resolutions.map(key => <button key={key} disabled={busy} className="ws-small-button"
        onClick={() => inspect(selected, key)}>{choices[key]}</button>)}</div>}
    {contract?.status === 'ready' && <>
      <p className="ws-help">이번 요청 · {lengths[contract.effective_profile.length]} · {wordings[contract.effective_profile.extractiveness]}{resolution && ' · ' + choices[resolution]}</p>
      <details><summary>GPT에 전달할 프롬프트 보기</summary><pre className="minute-text">{contract.prompt}</pre></details>
      <button type="button" className="ws-small-button" onClick={async () => {
        try { await navigator.clipboard.writeText(contract.prompt); setNotice('원문과 근거 번호가 포함된 프롬프트를 복사했습니다.'); }
        catch { setNotice('위 프롬프트를 펼쳐 직접 복사해 주세요.'); }
      }}>원문 번호와 함께 복사</button>
      <label>GPT 요약 붙여넣기<textarea rows={4} maxLength={24000} disabled={busy} value={summary}
        placeholder="각 문장 끝의 [근거 1] 표기를 포함해 붙여넣으세요." onChange={e => { setSummary(e.target.value); setSummaryKey(currentKey); setNotice(''); }} /></label>
      {summary.trim() && <><p className="minute-text minute-preview"><SavedReferences text={summary} doc={doc} code={code} preview locate={space ? undefined : locate} /></p>
      {!hasCitation && <p className="ws-help">문단 번호가 없어 원문 링크를 만들 수 없습니다.</p>}
      {summaryKey !== currentKey && <p role="status">원문 선택이나 분량 조건이 바뀌었습니다. 위에 이번 요청의 요약을 붙여넣어 주세요.</p>}
      <button className="ws-small-button" disabled={busy || summaryKey !== currentKey} onClick={saveSummary}>{code ? '이 요약을 팀에 저장' : '이 요약을 내 회의록에 저장'}</button></>}
    </>}
    {source && <section id={space ? 'meeting-evidence' : undefined} tabIndex={-1} ref={evidence} aria-labelledby={heading} className="minute-evidence">
      <h5 id={heading}>원문 · {doc.title} · 문단 {source.number}</h5>
      <blockquote className="minute-text">{source.text}</blockquote>
      <a href={permalink.href}>이 원문 문단 링크</a>
      {doc.url && <> · <a href={doc.url} target="_blank" rel="noopener noreferrer">출처 사이트 열기 · {doc.url}</a></>}
    </section>}
    {summaries.length > 0 && <details><summary>{code ? '팀이 저장한 요약' : '내가 저장한 요약'} ({summaries.length})</summary>
      {summaries.map(s => <button type="button" key={s.id} disabled={busy} className="minute-row" onClick={() => {
        setSelected(s.selected); setParagraph(null); inspect(s.selected, s.resolution, s.text);
      }}>{s.text.slice(0, 75)} · {s.created_at} UTC</button>)}</details>}
    </details>
    {notice && <p role="status">{notice}</p>}
  </article>;
}

export default function MeetingMinutes({ code, initiallyOpen = false }) {
  const params = new URLSearchParams(window.location.search);
  const initial = params.get('team') === code ? params.get('minutes') : null;
  const [opened, setOpened] = useState(initiallyOpen || Boolean(initial) || (params.get('team') === code && params.get('view') === 'minutes'));
  const [attempt, setAttempt] = useState(0);
  const [basis, setBasis] = useState(null);
  const [canEditBasis, setCanEditBasis] = useState(false);
  const [notice, setNotice] = useState('');
  const [rows, setRows] = useState([]);
  const [record, setRecord] = useState(null);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const base = '/api/teams/' + encodeURIComponent(code) + '/minutes';
  useEffect(() => {
    if (!opened) return;
    let current = true;
    setError('');
    setBusy(true);
    (async () => {
      const data = await call(base);
      if (!current) return;
      setRows(data.minutes); setBasis(data.basis); setCanEditBasis(Boolean(data.can_edit_basis));
      if (initial) {
        const result = await call(base, '/' + encodeURIComponent(initial));
        if (current) setRecord(result);
      }
    })().catch(e => { if (current) setError(e.message); }).finally(() => { if (current) setBusy(false); });
    return () => { current = false; };
  }, [base, initial, opened, attempt]);
  async function work(fn) {
    setBusy(true); setError('');
    try { await fn(); } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function create(body) {
    await work(async () => {
      try {
        const { minute } = await call(base, '', body);
        setRecord({ minute, summaries: [] }); setCreating(false);
      } finally {
        const fresh = await call(base);
        setRows(fresh.minutes); setBasis(fresh.basis);
      }
    });
  }
  async function saveBasis(body) {
    setNotice('');
    await work(async () => {
      try {
        const result = await call(base, '/basis', body);
        setBasis(result.basis);
        setNotice('팀 요약 기준을 저장했습니다.');
      } catch (error) {
        if (error.status === 409) setBasis((await call(base)).basis);
        throw error;
      }
    });
  }
  return <section className="team-minutes"><h3>팀 회의록</h3>
    {!opened ? <button type="button" className="ws-small-button" onClick={() => setOpened(true)}>팀 회의록 열기</button> : <>
      {basis && <a className="minute-import-link" href={'?view=space&room=' + encodeURIComponent(code)}>회의록 가져오기 · AI 요약 →</a>}
      {basis?.settings.topic && <p className="ws-help">팀 요약 기본값 · {lengths[basis.settings.length.value]} · {wordings[basis.settings.extractiveness.value]}{basis.settings.topic.value && ` · ${basis.settings.topic.value}`}</p>}
      {basis && canEditBasis && <details><summary>팀 회의록 요약 기준 설정</summary>
        <BasisForm key={basis.token} basis={basis} busy={busy} onSave={saveBasis} />
      </details>}
      {notice && <p role="status">{notice}</p>}
      {basis && <div className="minute-nav"><button type="button" disabled={busy} className="ws-small-button" onClick={() => work(async () => {
        const fresh = await call(base); setBasis(fresh.basis); setRows(fresh.minutes); setRecord(null); setCreating(true);
      })}>{Object.keys(basis.settings).length ? '팀 기준으로 새 회의록' : '새 팀 회의록'}</button>
      {meetingList(rows).map(r => <button type="button" className="minute-row" disabled={busy} key={r.id} onClick={() => work(async () => {
        const doc = await call(base, '/' + r.id); setRecord(doc); setCreating(false);
      })}>{r.title}</button>)}</div>}
      {creating && basis && <NoteForm basis={basis} busy={busy} onSave={create} />}
      {record && <MeetingReader key={record.minute.id} base={base} code={code} doc={record.minute} summaries={record.summaries}
        initialParagraph={initial === record.minute.id ? Number(params.get('paragraph')) : null}
        reload={async () => { const id = record.minute.id; const fresh = await call(base, '/' + id);
          setRecord(prev => prev?.minute.id === id ? fresh : prev); }} />}
      {error && <p role="alert">{error} {!basis && <button type="button" onClick={() => setAttempt(n => n + 1)}>다시 불러오기</button>}</p>}
      {busy && <p role="status">회의록을 불러오는 중…</p>}
    </>}
  </section>;
}
