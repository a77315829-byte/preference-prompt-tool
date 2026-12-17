import { useEffect, useRef, useState } from 'react';
import { checkTeamRules, TEAM_RULE_EXAMPLES } from './teamRuleChecks';

const LABELS = { compliant: '준수', violation: '위반', needs_review: '확인 필요' };

export default function TeamRuleReview({ context }) {
  const [answer, setAnswer] = useState('');
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);
  const rules = context.rules || [];

  async function inspect(event) {
    event.preventDefault();
    const current = ++request.current;
    setBusy(true); setResults(null); setError('');
    try {
      const next = await checkTeamRules(rules, answer, context.team_profile || context.profile);
      if (current === request.current) setResults(next);
    } catch {
      if (current === request.current) setError('코드 검사기를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
      if (current === request.current) setBusy(false);
    }
  }

  return <section className="coding-work-card team-rule-review">
    <h4>팀 규칙 일치 확인</h4>
    <p className="ws-help">{context.name} · 팀 기준 {context.revision}판. 붙여넣은 코드만 브라우저에서 검사합니다. 자동으로 판단할 수 없는 규칙은 확인 필요로 표시합니다.</p>
    {!rules.length ? <p>이 팀의 필수 규칙이 아직 없습니다. 팀장이 규칙을 추가하면 여기에서 확인할 수 있어요.</p> : <>
      <form onSubmit={inspect}>
        <label>AI가 만든 코드<textarea value={answer} maxLength={24000} rows={7} disabled={busy}
          placeholder="코드나 코드 블록이 포함된 AI 답변을 붙여넣으세요."
          onChange={event => { setAnswer(event.target.value); setResults(null); setError(''); }} /></label>
        <button type="submit" className="coding-primary-button" disabled={!answer.trim() || busy}>{busy ? '규칙 확인 중…' : '팀 규칙 확인하기'}</button>
      </form>
      {error && <p role="alert" className="ws-error">{error}</p>}
      {results && <div aria-live="polite">
        <h5>필수 규칙 {results.length}개 확인 결과</h5>
        <ul className="team-rule-results">{results.map(({ rule, status, reason }, index) => <li key={index}>
          <span className={`team-rule-status ${status}`}>{LABELS[status]}</span>
          <div><strong>{rule}</strong><p>{reason}</p></div>
        </li>)}</ul>
      </div>}
    </>}
    <details><summary>자동으로 확인할 수 있는 규칙</summary>
      <p className="ws-help">아래 문구를 팀 필수 규칙에 추가할 수 있어요. 앞의 세 가지는 JS/TS 코드에서 보이는 문법을 확인합니다. any 타입은 TypeScript 코드에서만 판단합니다.</p>
      <ul>{TEAM_RULE_EXAMPLES.map(rule => <li key={rule}>{rule}</li>)}</ul>
    </details>
  </section>;
}
