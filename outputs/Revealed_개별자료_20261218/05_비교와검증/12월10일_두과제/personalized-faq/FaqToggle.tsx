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
