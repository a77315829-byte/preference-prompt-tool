import { useState } from 'react';
import BasicFaq from './teamExamples/BasicFaq';
import StyledFaq from './teamExamples/StyledFaq';
import BasicSearch from './teamExamples/BasicSearch';
import StyledSearch from './teamExamples/StyledSearch';
import './ReactExamples.css';

// Fixed team experiment fixtures only. Never run a model response or user input.
const preferences = [
  ['code_structure', 'separated', '역할별 파일 분리'],
  ['style_management', 'theme', '테마로 디자인 값 관리'],
  ['type_detail', 'explicit', '타입 명시'],
];

function ColorExample({ themed, step }) {
  const blue = '#214dc8';
  const red = '#c03924';
  const accent = step ? red : blue;
  const text = themed ? accent : step === 2 ? red : blue;
  const [query, setQuery] = useState('바나나');
  const count = ['사과', '바나나', '딸기'].filter(name => name.includes(query.trim())).length;
  return <>
    <div className="rx-row">
      <input aria-label="상품명" value={query} onChange={e => setQuery(e.target.value)} />
      <button type="button" style={{ background: accent }} onClick={() => setQuery('')}>초기화</button>
    </div>
    <p style={{ color: text }}>검색 결과 {count}개</p>
    <code>{themed
      ? `theme.accent = "${accent}"\n버튼과 문구가 같은 값을 참조`
      : `버튼 배경  ${accent}\n결과 문구  ${text}`}</code>
  </>;
}

export default function ReactExamples({ axes = [] }) {
  const [sample, setSample] = useState('배송 FAQ');
  const [step, setStep] = useState(0);
  const isFaq = sample === '배송 FAQ';
  const color = sample === '색상 변경 실습';
  const variants = isFaq ? [BasicFaq, StyledFaq] : [BasicSearch, StyledSearch];
  const profile = Object.fromEntries((axes || []).map(axis => [axis.name, axis.estimate]));
  return <details className="react-examples">
    <summary>선호 지침을 적용하면 어떻게 달라질까요?</summary>
    <p>팀이 준비한 비교 예시입니다. 내 요청과 별도로 만든 두 코드를 직접 실행해 보세요.</p>
    <div className="rx-tabs">
      {['배송 FAQ', '상품 검색', '색상 변경 실습'].map(name =>
        <button key={name} type="button" aria-pressed={sample === name}
          onClick={() => { setSample(name); setStep(0); }}>{name}</button>)}
    </div>
    <p>{isFaq ? '양쪽에서 답변 보기를 누르세요. 오른쪽은 버튼과 여백을 별도 CSS에 지정했습니다.'
      : color ? '버튼과 결과 문구를 붉은색으로 바꿔 보세요. 오른쪽은 색상 하나를 공유합니다.'
        : '양쪽에 바나나 또는 포도를 입력해 보세요. 검색 동작과 코드를 각각 비교할 수 있습니다.'}</p>
    {color && <div className="rx-tabs">
      {['변경 전', '한 곳씩 수정', '왼쪽 문구도 수정'].map((name, index) =>
        <button key={name} type="button" aria-pressed={step === index} onClick={() => setStep(index)}>{name}</button>)}
    </div>}
    <div className="rx-panes">
      {variants.map((Component, i) => {
        const label = i ? '선호 지침 적용' : '일반 요청';
        return <section key={label + sample} aria-label={label} className="rx-pane">
          <strong>{label}</strong>
          <div className="rx-body">
            {color ? <ColorExample themed={Boolean(i)} step={step} /> : <Component />}
          </div>
          {!color && <code>{isFaq
            ? i ? 'FAQ.tsx + FAQ.css\nuseState<boolean>(false)' : 'FAQItem.tsx\nuseState(false)'
            : i ? 'ProductSearch.tsx + ProductSearch.styles.ts\nuseState<string>(\'\')\ncolor: theme.colors.primary'
              : "ProductSearch.tsx\nuseState('')\ncolor: '#1d4ed8'"}</code>}
        </section>;
      })}
    </div>
    <p role="status">{isFaq ? '12월 3일 자료 · 파일 분리와 타입 명시가 반영됐습니다. 색상은 테마로 관리하지 않았습니다.'
      : color ? ['현재 상품 검색 코드를 단순화한 실습입니다.', '왼쪽 문구는 그대로입니다. 오른쪽은 버튼과 문구가 함께 바뀌었습니다.', '왼쪽은 두 곳, 오른쪽은 한 곳을 수정했습니다.'][step]
        : '12월 10일 자료 · 두 구현 모두 검색 동작 3개를 통과했습니다. 작성 기준은 왼쪽 0개, 오른쪽 3개에 해당합니다.'}</p>
    <details className="rx-profile">
      <summary>팀의 실험 조건과 내 선택 비교</summary>
      {preferences.map(([key, value, label]) => <p key={key}>{label} · <b>{!profile[key] ? '내 선택 미정' : profile[key] === value ? '내 선택과 같음' : '내 선택과 다름'}</b></p>)}
      <small>실험 조건과 다른 선택도 유효합니다. 이 비교는 코드 품질을 채점하지 않습니다.</small>
    </details>
  </details>;
}
