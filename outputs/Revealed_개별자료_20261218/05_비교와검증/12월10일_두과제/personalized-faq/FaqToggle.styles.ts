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
