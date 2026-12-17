import { useEffect, useRef, useState } from 'react';
import TeamResult from '../../shared/components/TeamResult';
import TeamInvitation from '../../shared/components/TeamInvitation';
import CodingTeamPanel from '../coding-instructions/CodingTeamPanel';
import TeamSpace from './TeamSpace';
import '../coding-instructions/codingWorkflow.css';
import { CATEGORY_LABEL, axisValueLabel, teamCategory, teamCategoryLabel as categoryLabel } from '../../shared/domainLabels';
import {
  createTeam, fetchMyTeams, fetchTeam, formatUtc, groupByCategory, parseTeamInvite, readRecentTeams, rememberTeam,
} from '../../shared/teams';

// 팀 프롬프트 보기. 팀에 더하려면 그 카테고리 비교를 끝내야 하지만, 결과를 보는 데는
// 비교가 필요 없다 - 팀 코드만 있으면 된다 (GET /api/teams/<코드>). 로그인했으면 내가
// 참여한 팀을 카테고리별로 모아 보여 준다 (GET /api/teams).
function TeamsSection({ user, onBack, onLogin, onCompare, initialInvite = '', initialDomain = 'coding' }) {
  const [code, setCode] = useState('');
  const [mode, setMode] = useState(initialInvite ? 'join' : '');
  const [teamName, setTeamName] = useState('');
  const [domainKey, setDomainKey] = useState(teamCategory(initialDomain));
  const [myTeams, setMyTeams] = useState(null);
  const [recent, setRecent] = useState(() => readRecentTeams());
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const resultRef = useRef(null);
  const modal = useRef(null);
  const [created, setCreated] = useState(false);
  useEffect(() => {
    if (mode !== 'create') return;
    const dialog = modal.current;
    dialog.showModal();
    dialog.querySelector('input')?.focus();
    return () => dialog.close();
  }, [mode]);
  const requestId = useRef(0);

  useEffect(() => {
    if (!user) {
      setMyTeams(null);
      return;
    }
    fetchMyTeams().then(setMyTeams).catch((e) => { setMyTeams([]); setError(e.message); });
  }, [user?.id]);

  const open = async (teamCode) => {
    const id = ++requestId.current;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const team = await fetchTeam(parseTeamInvite(teamCode));
      if (id !== requestId.current) return;
      setResult(team);
      rememberTeam(team);
      setRecent(readRecentTeams());
      window.setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    } catch (e) {
      if (id !== requestId.current) return;
      setResult(null);
      setError(e.message);
    } finally {
      if (id === requestId.current) setBusy(false);
    }
  };

  useEffect(() => {
    if (initialInvite) {
      setMode('join');
      setCode(initialInvite);
      open(initialInvite);
    }
    return () => { requestId.current += 1; };
  }, [initialInvite]);

  const create = async (event) => {
    event.preventDefault();
    if (!user) { onLogin(); return; }
    const id = ++requestId.current;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const team = await createTeam(teamName.trim(), domainKey);
      if (id !== requestId.current) return;
      setCreated(true);
      setMode('');
      setTeamName('');
      setResult(team);
      rememberTeam(team);
      setRecent(readRecentTeams());
      if (user) fetchMyTeams().then(setMyTeams).catch(() => {});
      window.setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    } catch (e) {
      if (id === requestId.current) setError(e.message);
    } finally {
      if (id === requestId.current) setBusy(false);
    }
  };

  const submitCode = (event) => {
    event.preventDefault();
    if (code.trim()) open(code);
  };

  const canCompare = (domainKey) => Object.hasOwn(CATEGORY_LABEL, domainKey);
  const myCodes = new Set((myTeams || []).map((t) => t.code));
  const recentOthers = recent.filter((t) => canCompare(t.domain_key) && !myCodes.has(t.code));

  const teamRow = (t, detail) => (
    <li key={t.code} className={result?.code === t.code ? 'is-open' : ''}>
      <span className="ws-saved-title">{t.name || t.code}</span>
      {detail && <span className="ws-help">{detail}</span>}
      <button className="ws-small-button" type="button" disabled={busy} onClick={() => open(t.code)}>{myCodes.has(t.code) ? '팀 공간 열기' : '보기'}</button>
    </li>
  );

  if (user && result?.protected && result.is_member) {
    return <TeamSpace showInvite={created} key={result.code} team={result} user={user} onCompare={onCompare} onUpdate={setResult}
      onBack={() => { setCreated(false); setResult(null); fetchMyTeams().then(setMyTeams).catch(() => {}); }} />;
  }

  return (
    <section className="comparison-section teams-section" id="teams-section">
      <div className="comparison-inner">
        <button className="back-button" type="button" onClick={onBack}>← 카테고리로 돌아가기</button>
        <div className="comparison-heading">
          <p className="eyebrow">TEAM GUIDE</p>
          <h2>우리 팀의 AI 사용 기준을 맞춰요</h2>
          <p>
            코드 작성 방식이나 회의록 분량처럼, 팀원마다 원하는 AI 결과가 다를 수 있어요.
            각자의 선택을 모아 공통 지침을 만들고, 의견이 갈린 항목은 함께 확인하세요.
          </p>
          <div className="prompt-actions">
            <button className={mode === 'create' ? 'prompt-copy-button' : 'prompt-reset-button'} type="button" aria-pressed={mode === 'create'} disabled={busy}
              onClick={() => { if (!user) { onLogin(); return; } setMode('create'); setError(''); setResult(null); }}>{user ? '새 팀 만들기' : '로그인하고 새 팀 만들기'}</button>
            <button className={mode === 'join' ? 'prompt-copy-button' : 'prompt-reset-button'} type="button" aria-pressed={mode === 'join'} disabled={busy}
              onClick={() => { setMode('join'); setError(''); setResult(null); }}>초대받아서 참여하기</button>
          </div>
          <details className="ws-raw"><summary>기존 예시 비교의 팀 기준은 어떻게 정해지나요?</summary>
            <p className="ws-help">팀원별 선호를 한 사람당 한 표로 모아 항목별 기준을 만듭니다. 가장 많이 고른 값을 기본으로 삼고, 의견이 갈리거나 동률·미정인 항목을 표시합니다. 각자가 마지막에 ‘합치기’를 눌러야 반영됩니다. 실제 업무 기준으로 채택할지는 팀에서 검토해 결정하세요.</p>
          </details>
        </div>

        {user && <div className="ws-step">
          <h3>내 팀</h3>
          {myTeams === null && <p role="status">팀 목록을 불러오는 중…</p>}
          {myTeams?.length === 0 && <p>팀을 만들거나 초대 링크로 참여하면 여기에서 팀 공간을 열 수 있어요.</p>}
          {myTeams?.length > 0 && groupByCategory(myTeams).map(group => (
            <div className="teams-group" key={group.domainKey}>
              <p className="teams-category">{categoryLabel(group.domainKey)}</p>
              <ul className="ws-saved-list">
                {group.items.map(t => teamRow(t, `팀원 ${t.members}명 · 마지막 참여 ${formatUtc(t.updated_at)}`))}
              </ul>
            </div>
          ))}
        </div>}

        <div className="ws-step">
          <h3>새 코딩 지침의 네 가지 기준으로 연결하기</h3>
          <p className="ws-help">설명·주석·구성·출력 선호를 만든 뒤 팀을 생성하세요. 팀장이 정한 기본값·필수 규칙과 개인 선택을 비교하고, 다른 항목은 이번 작업에 따를 쪽을 직접 고릅니다. 자동 투표 집계와는 별도입니다.</p>
          <button className="prompt-copy-button" type="button" onClick={() => user ? onCompare('coding_profile', '') : onLogin()}>코딩 지침으로 팀 만들기</button>
        </div>

        {user && mode === 'create' && (
          <dialog className="team-dialog" ref={modal} aria-labelledby="create-heading"
            onCancel={event => { event.preventDefault(); if (!busy) { setMode(''); setError(''); } }}>
          <form className="ws-step" onSubmit={create}>
            <h3 id="create-heading">새 팀 만들기</h3>
            <label className="task-input-label" htmlFor="new-team-name">팀 이름</label>
            <input id="new-team-name" className="ws-input" placeholder="예: 함께 만드는 프론트엔드팀" maxLength={60} required value={teamName}
              onChange={(e) => setTeamName(e.target.value)} />
            <label className="task-input-label" htmlFor="new-team-domain">이번에 함께 맞출 기준</label>
            <select id="new-team-domain" className="ws-input" value={domainKey} onChange={(e) => setDomainKey(e.target.value)}>
              <option value="coding">{categoryLabel('coding')}</option>
              <option value="summarization_ko">{categoryLabel('summarization_ko')}</option>
            </select>
            <p className="ws-help">{domainKey === 'coding'
              ? 'React 예시를 비교해 코드 구조, 스타일 관리, 타입 작성 기준을 정합니다.'
              : '각자 한국어 또는 영어 원문으로 비교하고, 같은 팀의 요약 기준에 선호를 합칩니다.'} 팀을 만들면 초대 링크가 준비됩니다.</p>
            <div className="prompt-actions"><button className="prompt-copy-button" type="submit" disabled={busy || !teamName.trim()}>
              {busy ? '준비하는 중…' : '팀 만들고 초대 준비하기'}
            </button>
            <button type="button" className="prompt-reset-button" disabled={busy} onClick={() => { setMode(''); setError(''); }}>취소</button></div>
            {error && <p className="ws-error" role="alert">{error}</p>}
          </form>
          </dialog>
        )}
        {mode === 'join' && (
        <form className="ws-step" onSubmit={submitCode}>
          <h3>받은 초대를 확인해요</h3>
          <label className="task-input-label" htmlFor="team-invite">초대 링크 또는 기존 팀 코드</label>
          <div className="team-form">
            <input id="team-invite" placeholder="팀원이 보낸 초대 링크를 붙여 넣으세요" value={code} maxLength={2048}
              onChange={(e) => setCode(e.target.value)} />
            <button className="prompt-copy-button" type="submit" disabled={busy || !code.trim()}>{busy ? '확인하는 중…' : '초대 확인하기'}</button>
          </div>
          <p className="ws-help">초대를 확인한 뒤 아래에서 내 선호 고르기를 시작하세요. 기존 팀 코드로도 참여할 수 있어요.</p>
        </form>
        )}

        {mode !== 'create' && error && <p className="ws-error" role="alert">{error}</p>}
        {result?.domain_key === 'coding_profile' && <div ref={resultRef} className="coding-workflow">
          <CodingTeamPanel key={result.code} user={user} onLogin={onLogin} initialCode={result.code}
            onJoined={setResult}
            onStart={(code, profile) => onCompare('coding_profile', code, '', profile)} />
        </div>}
        {result && result.domain_key !== 'coding_profile' && (
          <div className="ws-step team-start" ref={resultRef}>
            <p className="question-eyebrow">팀 준비 완료 · 다음은 내 선호 고르기</p>
            <h3>{result.name || result.code}</h3>
            <p>{categoryLabel(result.domain_key)} · 선호를 합친 팀원 {result.members.length}명</p>
            <p className="ws-help">{result.requires_join ? '팀원 이름과 지침은 참여 후 공개됩니다. 로그인하고 비교를 마친 뒤 내 선호를 합쳐 주세요.' : result.members.length ? '기존 팀 기준을 확인하고 내 선호를 더할 수 있어요.' : '아직 모인 선호가 없어요. 첫 번째로 내 취향을 골라 주세요.'}</p>
            {canCompare(result.domain_key) && (
              <div className="prompt-actions">
                <button className="prompt-copy-button" type="button" disabled={result.requires_join && !result.invite_open}
                  onClick={() => result.requires_join && !user ? onLogin() : onCompare(result.domain_key, result.code, result.name || result.code)}>내 선호 고르기 시작</button>
              </div>
            )}
            <p className="ws-help">‘내 선호를 팀 기준에 합치기’를 누르면 비교에서 고른 선호만 공유됩니다.</p>
            <TeamInvitation key={result.code} team={result} onChange={setResult} />
            {result.members.length > 0 && (
              <details className="ws-raw"><summary>현재 모인 팀 기준 보기</summary>
                <TeamResult key={result.code} teamResult={result} valueLabel={axisValueLabel} />
              </details>
            )}
          </div>
        )}

        {!user && <div className="ws-step"><h3>내 팀</h3>
          <p>로그인하면 참여한 팀의 공간을 다시 열 수 있어요.</p>
          <button className="prompt-copy-button" type="button" onClick={onLogin}>로그인</button>
        </div>}

        {recentOthers.length > 0 && (
          <div className="ws-step">
            <p className="question-eyebrow">이 브라우저에서 최근 본 팀</p>
            <ul className="ws-saved-list">
              {recentOthers.map((t) => teamRow(t, categoryLabel(t.domain_key)))}
            </ul>
          </div>
        )}

      </div>
    </section>
  );
}

export default TeamsSection;
