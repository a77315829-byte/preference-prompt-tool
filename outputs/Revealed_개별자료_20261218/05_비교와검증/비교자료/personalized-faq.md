# 개인화 지시를 적용한 FAQ 코드

컴포넌트와 스타일을 두 파일로 나누고, 스타일 값은 스타일 파일 안의 디자인 토큰으로 관리합니다. React 외의 라이브러리는 사용하지 않습니다.

FaqToggle.tsx

```tsx
import { useId, useState, type ReactElement } from "react";
import { faqStyles } from "./FaqToggle.styles";

export default function FaqToggle(): ReactElement {
  const [isOpen, setIsOpen] = useState<boolean>(false);
  const answerId: string = useId();

  function toggleAnswer(): void {
    setIsOpen((previous: boolean): boolean => !previous);
  }

  return (
    <section style={faqStyles.card} aria-label="배송 안내">
      <h2 style={faqStyles.question}>배송은 얼마나 걸리나요?</h2>
      <button
        type="button"
        style={faqStyles.button}
        aria-expanded={isOpen}
        aria-controls={isOpen ? answerId : undefined}
        onClick={toggleAnswer}
      >
        {isOpen ? "답변 닫기" : "답변 보기"}
      </button>
      {isOpen && (
        <p id={answerId} style={faqStyles.answer}>
          배송은 2~3일 걸립니다.
        </p>
      )}
    </section>
  );
}
```

FaqToggle.styles.ts

```ts
import type { CSSProperties } from "react";

const theme = {
  colors: {
    surface: "#ffffff",
    text: "#172b4d",
    primary: "#195ccc",
    onPrimary: "#ffffff",
    border: "#d8e5f5",
    answerSurface: "#eef5ff",
  },
  spacing: { small: 12, medium: 20, large: 28 },
  typography: {
    family: 'system-ui, -apple-system, "Segoe UI", sans-serif',
    questionSize: 22,
    bodySize: 16,
    bold: 700,
    lineHeight: 1.6,
  },
  radius: { card: 20, control: 10 },
} as const;

type FaqStyleName = "card" | "question" | "button" | "answer";

export const faqStyles: Record<FaqStyleName, CSSProperties> = {
  card: {
    boxSizing: "border-box",
    width: "100%",
    maxWidth: 480,
    padding: theme.spacing.large,
    background: theme.colors.surface,
    border: `1px solid ${theme.colors.border}`,
    borderRadius: theme.radius.card,
    color: theme.colors.text,
    fontFamily: theme.typography.family,
    lineHeight: theme.typography.lineHeight,
  },
  question: {
    margin: 0,
    marginBottom: theme.spacing.medium,
    fontSize: theme.typography.questionSize,
    fontWeight: theme.typography.bold,
    overflowWrap: "anywhere",
  },
  button: {
    minHeight: 44,
    padding: `${theme.spacing.small}px ${theme.spacing.medium}px`,
    border: 0,
    borderRadius: theme.radius.control,
    background: theme.colors.primary,
    color: theme.colors.onPrimary,
    fontFamily: theme.typography.family,
    fontSize: theme.typography.bodySize,
    fontWeight: theme.typography.bold,
    lineHeight: theme.typography.lineHeight,
    cursor: "pointer",
  },
  answer: {
    margin: 0,
    marginTop: theme.spacing.medium,
    padding: theme.spacing.medium,
    borderRadius: theme.radius.control,
    background: theme.colors.answerSurface,
    fontSize: theme.typography.bodySize,
    overflowWrap: "anywhere",
  },
};
```
