import { useId, useRef, useState } from "react";

const products = ["사과", "바나나", "딸기"];

export default function ProductSearch() {
  const [query, setQuery] = useState("");
  const searchId = useId();
  const input = useRef<HTMLInputElement>(null);
  const results = products.filter(
    product => product.includes(query.trim())
  );

  function reset() {
    setQuery("");
    input.current?.focus();
  }

  return (
    <section aria-label="상품 검색" style={{
      color: "#172948",
      padding: 24,
      background: "#fff",
      border: "1px solid #dce3f1",
      borderRadius: 16,
    }}>
      <h2 style={{ margin: "0 0 18px" }}>상품 검색</h2>
      <label htmlFor={searchId}>상품명</label>
      <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
        <input
          id={searchId}
          ref={input}
          type="search"
          value={query}
          onChange={event => setQuery(event.target.value)}
          placeholder="상품명 검색"
          style={{
            minWidth: 0, flex: 1, padding: 12,
            border: "1px solid #9dabc4", borderRadius: 8,
            font: "inherit"
          }}
        />
        <button
          type="button"
          onClick={reset}
          style={{
            padding: "0 18px", background: "#214dc8",
            color: "#fff", border: 0, borderRadius: 8,
            font: "inherit", cursor: "pointer"
          }}
        >
          초기화
        </button>
      </div>
      <p role="status" style={{ color: "#214dc8" }}>
        {results.length ? "검색 결과 " + results.length + "개" : "검색 결과 없음 · 0개"}
      </p>
      <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {results.map(product => (
          <li key={product} style={{ padding: 10, borderTop: "1px solid #dce3f1" }}>
            {product}
          </li>
        ))}
      </ul>
    </section>
  );
}
