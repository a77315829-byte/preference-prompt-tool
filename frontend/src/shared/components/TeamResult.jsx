import { useState } from 'react';
import ExportPanel from './ExportPanel';
import PromptLanguageSwitch from './PromptLanguageSwitch';

// 팀 결과: 팀원, 항목마다 갈린 정도, 팀 공통 지침와 도구별 내보내기.
// 비교 결과 화면의 팀 칸과 팀 공통 지침 화면이 같이 쓴다.
function TeamResult({ teamResult, valueLabel = (axis, value) => value }) {
  const [language, setLanguage] = useState(null);
  const [target, setTarget] = useState(teamResult.domain_key);
  const output = target === teamResult.domain_key ? teamResult : teamResult.alternate_summary || teamResult;
  const wording = output.prompts?.[language] ? language : output.prompt_language;
  return (
    <div className="team-result">
      <p><strong>{teamResult.name || teamResult.code}</strong> · 팀원 {teamResult.members.length}명: {teamResult.members
        .map((m) => ((teamResult.signedIn || []).includes(m) ? `${m} (로그인)` : m)).join(', ')}</p>
      <ul className="team-agreements">
        {teamResult.agreements.map((a) => (
          <li key={a.axis} className={a.agreed ? 'agreed' : 'split'}>
            <strong>{a.label}</strong>
            {a.undecided
              ? ' — 아무도 선호를 정하지 않아 팀 공통 지침에 넣지 않았습니다'
              : a.agreed
              ? ` — 모두 같음: ${valueLabel(a.axis, a.team_value)}`
              : ` — 합의 필요: ${Object.entries(a.votes).map(([v, n]) => `${valueLabel(a.axis, v)} ${n}명`).join(', ')}${
                a.tied
                  ? (a.team_value
                    ? ` (동률이라 팀이 정해야 합니다. 지금 팀 공통 지침는 선호가 조금 더 기운 쪽인 ${valueLabel(a.axis, a.team_value)})`
                    : ' (의견이 같은 수로 갈려 팀이 정해야 합니다. 팀 공통 지침에는 넣지 않았습니다)')
                  : ` (팀 공통 지침는 다수 쪽 ${valueLabel(a.axis, a.team_value)} - 한 사람 한 표)`}`}
          </li>
        ))}
      </ul>
      <p className="team-help">아래 지침을 복사하거나 도구별 파일로 받아 사용하세요. 합의가 필요한 항목은 팀원끼리 확인한 뒤 사용하세요.</p>
      {teamResult.alternate_summary && <>
        <div className="language-switch" role="group" aria-label="요약 결과 언어">
          {['summarization_ko', 'summarization'].map(key =>
            <button type="button" key={key} aria-pressed={target === key} onClick={() => setTarget(key)}>
              {key === 'summarization_ko' ? '한국어로 요약' : '영어로 요약'}
            </button>)}
        </div>
        <p className="ws-help">프롬프트 문구 언어</p>
      </>}
      <PromptLanguageSwitch languages={Object.keys(output.prompts || {})} value={wording} onChange={setLanguage} />
      <pre className="prompt-box"><code>{output.prompts?.[wording] || output.prompt}</code></pre>
      <ExportPanel key={target + wording} exports={output.exports_by_language?.[wording] || output.exports} />
    </div>
  );
}

export default TeamResult;
