import { useEffect, useRef, useState } from 'react';
import TeamInvitation from '../../shared/components/TeamInvitation';
import TeamResult from '../../shared/components/TeamResult';
import { axisValueLabel, teamCategoryLabel as categoryLabel } from '../../shared/domainLabels';
import CodingTeamPanel from '../coding-instructions/CodingTeamPanel';
import TeamRuleReview from '../coding-instructions/TeamRuleReview';
import MeetingMinutes from './MeetingMinutes';

export default function TeamSpace({ team, user, showInvite = false, onBack, onCompare, onUpdate }) {
  const coding = team.domain_key === 'coding_profile';
  const minutes = ['coding', 'coding_profile', 'summarization', 'summarization_ko'].includes(team.domain_key);
  const [tab, setTab] = useState(() => {
    if (showInvite) return 'invite';
    const params = new URLSearchParams(window.location.search);
    return minutes && params.get('team') === team.code && (params.has('minutes') || params.get('view') === 'minutes') ? 'minutes' : 'guide';
  });
  const [minutesOpened, setMinutesOpened] = useState(tab === 'minutes');
  const [copyStatus, setCopyStatus] = useState('');
  const heading = useRef(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView?.({ block: 'start' });
  }, []);
  const tabs = [['guide', '팀 기준'], ...(minutes ? [['minutes', '팀 회의록']] : []), ...(coding ? [['review', '팀 규칙 일치 확인']] : []), ['invite', '팀원 초대']];

  function selectTab(id) {
    if (id === 'minutes') setMinutesOpened(true);
    setTab(id);
  }

  async function copyPrompt() {
    try { await navigator.clipboard.writeText(team.prompt); setCopyStatus('팀 프롬프트를 복사했어요.'); }
    catch { setCopyStatus('자동으로 복사할 수 없습니다. 위 지침을 직접 선택해 주세요.'); }
  }

  return <section className="comparison-section teams-section" aria-labelledby="team-space-title">
    <div className="comparison-inner">
      <button className="back-button" type="button" onClick={onBack}>← 내 팀 목록</button>
      <div className="comparison-heading">
        <p className="eyebrow">팀 공간 · 참여 중</p>
        <h2 id="team-space-title" ref={heading} tabIndex={-1}>{team.name || team.code}</h2>
        <p>{categoryLabel(team.domain_key)} · {team.can_manage ? '팀장' : '팀원'}</p>
      </div>
      <div className="coding-work-tabs" role="group" aria-label="팀 공간 기능">
        {tabs.map(([id, label]) => <button key={id} className="ws-small-button" type="button" aria-pressed={tab === id}
          onClick={() => selectTab(id)}>{label}</button>)}
      </div>
      {coding && <div className="coding-workflow" hidden={tab !== 'guide'}>
        <CodingTeamPanel key={team.revision} initialTeam={team} user={user} onTeamChange={onUpdate}
          onStart={(code, profile) => onCompare('coding_profile', code, '', profile)} />
        <details className="coding-work-card"><summary>팀 프롬프트 확인 및 복사</summary>
          <label>팀 프롬프트<textarea readOnly rows={7} value={team.prompt} /></label>
          <button type="button" className="coding-secondary-button" onClick={copyPrompt}>팀 프롬프트 복사</button>
          {copyStatus && <p role="status">{copyStatus}</p>}
        </details>
      </div>}
      {tab === 'guide' && !coding && <div className="ws-step">
        <h3>현재 모인 팀 기준</h3>
        {team.members.length ? <TeamResult key={team.code} teamResult={team} valueLabel={axisValueLabel} /> : <p>아직 합쳐진 선호가 없습니다.</p>}
        <button className="prompt-copy-button" type="button" onClick={() => onCompare(team.domain_key, team.code, team.name)}>내 선호 고르기 시작</button>
      </div>}
      {minutesOpened && <div hidden={tab !== 'minutes'}><MeetingMinutes key={team.code} code={team.code} initiallyOpen /></div>}
      {coding && <div className="coding-workflow" hidden={tab !== 'review'}><TeamRuleReview key={`${team.code}:${team.revision}`} context={team} /></div>}
      {tab === 'invite' && <div className="ws-step"><TeamInvitation key={team.code} team={team} onChange={onUpdate} /></div>}
    </div>
  </section>;
}
