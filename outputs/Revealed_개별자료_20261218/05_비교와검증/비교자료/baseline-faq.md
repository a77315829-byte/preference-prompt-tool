# FAQ 비교본 — 개인화 지시 없음

ChatGPT 서브에이전트가 비교 실험용으로 작성한 코드입니다. 프로젝트 API를 호출한 결과가 아닙니다.

FaqToggle.tsx

```tsx
import { useId, useState } from 'react';
import type { CSSProperties } from 'react';

export default function FaqToggle() {
  const [isOpen, setIsOpen] = useState(false);
  const answerId = useId();
  const questionId = `${answerId}-question`;

  return (
    <section aria-labelledby={questionId} style={styles.card}>
      <span style={styles.badge}>자주 묻는 질문</span>
      <h2 id={questionId} style={styles.question}>
        배송은 얼마나 걸리나요?
      </h2>
      <p style={styles.description}>배송에 대한 안내를 확인해 보세요.</p>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={answerId}
        onClick={() => setIsOpen((previous) => !previous)}
        style={styles.button}
      >
        {isOpen ? '답변 닫기' : '답변 보기'}
      </button>
      {isOpen && (
        <p id={answerId} style={styles.answer}>
          배송은 2~3일 걸립니다.
        </p>
      )}
    </section>
  );
}

const styles: Record<string, CSSProperties> = {
  card: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: 520,
    padding: 32,
    border: '1px solid #dbe7f5',
    borderRadius: 24,
    backgroundColor: '#ffffff',
    boxShadow: '0 12px 36px rgba(30, 64, 110, 0.08)',
    color: '#172b4d',
    fontFamily: 'system-ui, sans-serif',
  },
  badge: {
    display: 'inline-block',
    padding: '6px 10px',
    borderRadius: 8,
    backgroundColor: '#eff6ff',
    color: '#1d4ed8',
    fontSize: 13,
    fontWeight: 700,
  },
  question: {
    margin: '20px 0 10px',
    fontSize: 24,
    lineHeight: 1.4,
    letterSpacing: '-0.5px',
    overflowWrap: 'anywhere',
  },
  description: {
    margin: '0 0 24px',
    color: '#526580',
    fontSize: 15,
    lineHeight: 1.6,
  },
  button: {
    minHeight: 44,
    padding: '12px 20px',
    border: 0,
    borderRadius: 12,
    backgroundColor: '#2563eb',
    color: '#ffffff',
    font: 'inherit',
    fontWeight: 700,
    cursor: 'pointer',
  },
  answer: {
    margin: '24px 0 0',
    padding: 20,
    borderRadius: 14,
    backgroundColor: '#eff6ff',
    color: '#1e3a5f',
    fontSize: 16,
    lineHeight: 1.7,
  },
};
```

작은 FAQ 기능에 맞춰 상태와 스타일을 한 파일에 두었습니다. 버튼의 기본 키보드 동작과 포커스 표시를 유지하며, 펼침 상태와 답변 영역을 접근성 속성으로 연결했습니다.
