# 개인화 지시를 적용한 상품 검색 코드

ProductSearch.tsx

```tsx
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
```

ProductSearch.styles.ts

```ts
import type { CSSProperties } from "react";

const theme = {
  colors: {
    surface: "#ffffff",
    text: "#172b4d",
    primary: "#195ccc",
    border: "#d8e5f5",
    itemSurface: "#eef5ff",
  },
  spacing: { small: 8, medium: 16, large: 28 },
  typography: {
    family: 'system-ui, -apple-system, "Segoe UI", sans-serif',
    titleSize: 24,
    bodySize: 16,
    bold: 700,
    lineHeight: 1.6,
  },
  radius: { card: 20, control: 10 },
} as const;

type SearchStyleName = "card" | "title" | "label" | "input" | "list" | "item" | "empty";

export const searchStyles: Record<SearchStyleName, CSSProperties> = {
  card: {
    boxSizing: "border-box",
    width: "100%",
    maxWidth: 480,
    padding: theme.spacing.large,
    border: `1px solid ${theme.colors.border}`,
    borderRadius: theme.radius.card,
    background: theme.colors.surface,
    color: theme.colors.text,
    fontFamily: theme.typography.family,
    fontSize: theme.typography.bodySize,
    lineHeight: theme.typography.lineHeight,
  },
  title: {
    margin: 0,
    marginBottom: theme.spacing.medium,
    fontSize: theme.typography.titleSize,
    fontWeight: theme.typography.bold,
  },
  label: {
    display: "block",
    marginBottom: theme.spacing.small,
    color: theme.colors.primary,
    fontWeight: theme.typography.bold,
  },
  input: {
    boxSizing: "border-box",
    width: "100%",
    minHeight: 44,
    padding: theme.spacing.small,
    border: `1px solid ${theme.colors.primary}`,
    borderRadius: theme.radius.control,
    background: theme.colors.surface,
    color: theme.colors.text,
    fontFamily: theme.typography.family,
    fontSize: theme.typography.bodySize,
    lineHeight: theme.typography.lineHeight,
  },
  list: {
    display: "grid",
    gap: theme.spacing.small,
    margin: 0,
    marginTop: theme.spacing.medium,
    padding: 0,
    listStyle: "none",
  },
  item: {
    padding: theme.spacing.medium,
    borderRadius: theme.radius.control,
    background: theme.colors.itemSurface,
    overflowWrap: "anywhere",
  },
  empty: {
    margin: 0,
    marginTop: theme.spacing.medium,
    color: theme.colors.text,
  },
};
```
