import { useId, useState, type ChangeEvent, type ReactElement } from "react";
import { searchStyles } from "./ProductSearch.styles";

const products: readonly string[] = ["사과", "바나나", "딸기"];

export default function ProductSearch(): ReactElement {
  const [query, setQuery] = useState<string>("");
  const inputId: string = useId();
  const filteredProducts: readonly string[] = products.filter(
    (product: string): boolean => product.includes(query),
  );

  function handleQueryChange(event: ChangeEvent<HTMLInputElement>): void {
    setQuery(event.target.value);
  }

  return (
    <section style={searchStyles.card} aria-label="상품 검색">
      <h2 style={searchStyles.title}>상품 검색</h2>
      <label htmlFor={inputId} style={searchStyles.label}>
        상품명 검색
      </label>
      <input
        id={inputId}
        type="text"
        value={query}
        onChange={handleQueryChange}
        style={searchStyles.input}
      />
      {filteredProducts.length > 0 ? (
        <ul style={searchStyles.list}>
          {filteredProducts.map(
            (product: string): ReactElement => (
              <li key={product} style={searchStyles.item}>
                {product}
              </li>
            ),
          )}
        </ul>
      ) : (
        <p role="status" style={searchStyles.empty}>
          검색 결과 없음
        </p>
      )}
    </section>
  );
}
