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
