import {
  useId, useRef, useState,
  type ChangeEvent, type ReactElement,
} from "react";
import { styles } from "./ProductSearch.styles";

const products: readonly string[] = ["사과", "바나나", "딸기"];

export default function ProductSearch(): ReactElement {
  const [query, setQuery] = useState<string>("");
  const searchId: string = useId();
  const input = useRef<HTMLInputElement>(null);
  const results: readonly string[] = products.filter(
    (product: string): boolean => product.includes(query.trim())
  );

  function change(event: ChangeEvent<HTMLInputElement>): void {
    setQuery(event.target.value);
  }

  function reset(): void {
    setQuery("");
    input.current?.focus();
  }

  return (
    <section aria-label="상품 검색" style={styles.card}>
      <h2 style={styles.heading}>상품 검색</h2>
      <label htmlFor={searchId}>상품명</label>
      <div style={styles.row}>
        <input
          id={searchId}
          ref={input}
          type="search"
          value={query}
          onChange={change}
          placeholder="상품명 검색"
          style={styles.input}
        />
        <button
          type="button"
          onClick={reset}
          style={styles.button}
        >
          초기화
        </button>
      </div>
      <p role="status" style={styles.status}>
        {results.length ? "검색 결과 " + results.length + "개" : "검색 결과 없음 · 0개"}
      </p>
      <ul style={styles.list}>
        {results.map((product: string): ReactElement => (
          <li key={product} style={styles.item}>
            {product}
          </li>
        ))}
      </ul>
    </section>
  );
}
