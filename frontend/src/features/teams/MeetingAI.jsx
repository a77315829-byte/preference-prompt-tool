import { useEffect, useRef, useState } from 'react';

function CitedSummary({ result }) {
  const [active, setActive] = useState(null);
  const source = useRef(null);
  const origin = useRef(null);
  function jump(n, button) {
    origin.current = button;
    setActive(n);
    source.current.open = true;
    requestAnimationFrame(() => {
      const target = source.current?.querySelector('[data-sentence="' + n + '"]');
      target?.focus({ preventScroll: true });
      target?.scrollIntoView({ block: 'center' });
    });
  }
  function back() {
    origin.current?.focus({ preventScroll: true });
    origin.current?.scrollIntoView({ block: 'center' });
  }
  return <>
    <section className="meeting-digest" aria-label="AI 요약">
      <h5>AI 요약</h5>
      <p className="ws-help">{result.model} · 밑줄 친 요약을 누르면 원문 문장이 강조됩니다. 숫자는 추가로 연결된 문장입니다.</p>
      {['결정 사항', '할 일', '미결 사항', '주요 논의'].map(group => {
        const rows = result.items.filter(item => item.group === group);
        return rows.length ? <section key={group}><h5>{group}</h5>
          <ul>{rows.map((item, i) => <li key={i}>{!item.refs.length && item.text}
            {item.refs.map((n, j) => <button type="button" key={n} aria-label={`${j ? '추가' : item.text} 원문 문장 ${n} 보기`}
              className="meeting-cite" aria-current={active === n ? 'location' : undefined} title={result.pieces[n-1].trim().slice(0, 120)}
              onClick={event => jump(n, event.currentTarget)}>{j ? <sup>[{n}]</sup> : item.text}</button>)}</li>)}</ul>
        </section> : null;
      })}
    </section>
    <details ref={source} className="minute-full-source cited-source">
      <summary>원문 전체 보기</summary>
      {active && <button className="ws-small-button return-cite" type="button" onClick={back}>↑ 요약으로 돌아가기</button>}
      <pre className="minute-text" aria-label="전체 회의록 원문">{result.pieces.map((piece, i) =>
        <span key={i}>{piece.slice(0, piece.length - piece.trimStart().length)}<span data-sentence={i+1}
          className={active === i+1 ? 'cited-line' : ''} tabIndex={-1}>{piece.trim()}</span>{piece.slice(piece.trimEnd().length)}</span>)}</pre>
    </details>
  </>;
}

export default function MeetingAI({ doc, code, call, reload }) {
  const [quote, setQuote] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (doc.ai_summary) return;
    let alive = true;
    call('/api/my-space', '/ai-quote', { id: doc.id, team: code })
      .then(data => { if (alive) setQuote(data); })
      .catch(e => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [doc.id, doc.ai_summary, code, call, attempt]);
  async function run() {
    if (lock.current || !quote?.available) return;
    lock.current = true; setBusy(true); setError('');
    try {
      await call('/api/my-space', '/ai-summary', { id: doc.id, team: code, confirm: quote.token });
      await reload();
    } catch (e) {
      setQuote(null); setError(e.message);
    } finally { lock.current = false; setBusy(false); }
  }
  if (doc.ai_summary) return <CitedSummary result={doc.ai_summary} />;
  return <section className="meeting-digest">
    <h5>AI로 회의록 정리</h5>
    <p>결정 사항과 할 일, 담당자·기한, 미결 사항을 원문 근거와 함께 정리합니다.</p>
    {quote && <>
      {quote.cached && <p className="ws-help">같은 원문과 기준으로 만든 요약이 있습니다. 추가 비용이 없습니다.</p>}
      {!quote.available ? <p role="status">이 서버에서는 AI 요약이 꺼져 있습니다. 원문은 저장됐습니다.</p> :
        <>{!quote.cached && <p className="ws-help">실행하면 전체 원문과 지침을 OpenAI에 전송하며 API 사용료가 발생합니다. {code ? '요약은 팀원과 공유됩니다.' : '내 회의록에만 저장됩니다.'}</p>}
          <button type="button" className="prompt-copy-button" onClick={run} disabled={busy}>
            {busy ? '요약하는 중…' : quote.cached ? '저장된 AI 요약 불러오기' : 'AI 요약 실행'}</button></>}
    </>}
    {!quote && !error && <p role="status">AI 요약 준비 중…</p>}
    {error && <p role="alert">{error} <button type="button" className="ws-small-button" onClick={() => { setError(''); setAttempt(n => n+1); }}>다시 확인</button></p>}
  </section>;
}
