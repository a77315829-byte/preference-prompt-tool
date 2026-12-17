import type { CSSProperties } from "react";

const theme = {
  accent: "#214dc8",
  ink: "#172948",
  surface: "#fff",
  border: "1px solid #dce3f1",
  inputBorder: "1px solid #9dabc4",
  gap: 8,
  radius: 8,
  largeRadius: 16,
  itemPadding: 10,
  fieldPadding: 12,
  headingGap: 18,
  inset: 24,
  buttonPadding: "0 18px",
  font: "inherit",
} as const;

export const styles = {
  card: {
    color: theme.ink,
    padding: theme.inset,
    background: theme.surface,
    border: theme.border,
    borderRadius: theme.largeRadius,
  },
  heading: { margin: 0, marginBottom: theme.headingGap },
  row: {
    display: "flex",
    gap: theme.gap,
    marginTop: theme.gap,
  },
  input: {
    minWidth: 0,
    flex: 1,
    padding: theme.fieldPadding,
    border: theme.inputBorder,
    borderRadius: theme.radius,
    font: theme.font,
  },
  button: {
    padding: theme.buttonPadding,
    background: theme.accent,
    color: theme.surface,
    border: 0,
    borderRadius: theme.radius,
    font: theme.font,
    cursor: "pointer",
  },
  status: { color: theme.accent },
  list: { listStyle: "none", padding: 0, margin: 0 },
  item: { padding: theme.itemPadding, borderTop: theme.border },
} satisfies Record<string, CSSProperties>;
