# 상품 검색 비교본 — 개인화 지시 없음

ChatGPT 서브에이전트가 비교 실험용으로 작성한 코드입니다. 프로젝트 API를 호출한 결과가 아닙니다.

ProductSearch.tsx

```tsx
import { useId, useState } from 'react';
import type { CSSProperties } from 'react';

const products = ['사과', '바나나', '딸기'];

export default function ProductSearch() {
  const [query, setQuery] = useState('');
  const searchId = useId();
  const titleId = `${searchId}-title`;
  const filteredProducts = products.filter((product) => product.includes(query));

  return (
    <section aria-labelledby={titleId} style={styles.card}>
      <h2 id={titleId} style={styles.title}>상품 검색</h2>
      <label htmlFor={searchId} style={styles.label}>상품명 검색</label>
      <input
        id={searchId}
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        style={styles.input}
      />
      <div aria-live="polite">
        {filteredProducts.length > 0 ? (
          <ul style={styles.list}>
            {filteredProducts.map((product) => (
              <li key={product} style={styles.item}>{product}</li>
            ))}
          </ul>
        ) : (
          <p style={styles.empty}>검색 결과 없음</p>
        )}
      </div>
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
  title: {
    margin: '0 0 28px',
    fontSize: 26,
    lineHeight: 1.4,
    letterSpacing: '-0.5px',
  },
  label: {
    display: 'block',
    marginBottom: 10,
    fontSize: 15,
    fontWeight: 700,
    color: '#1d4ed8',
  },
  input: {
    boxSizing: 'border-box',
    width: '100%',
    minHeight: 48,
    padding: '12px 16px',
    border: '1px solid #93b4ed',
    borderRadius: 12,
    backgroundColor: '#ffffff',
    color: '#172b4d',
    font: 'inherit',
  },
  list: {
    display: 'grid',
    gap: 10,
    margin: '24px 0 0',
    padding: 0,
    listStyle: 'none',
  },
  item: {
    padding: '16px 18px',
    borderRadius: 12,
    backgroundColor: '#eff6ff',
    color: '#1e3a5f',
    fontSize: 16,
    lineHeight: 1.5,
  },
  empty: {
    margin: '24px 0 0',
    padding: '20px 16px',
    borderRadius: 12,
    backgroundColor: '#eff6ff',
    color: '#526580',
    textAlign: 'center',
    lineHeight: 1.5,
  },
};
```
