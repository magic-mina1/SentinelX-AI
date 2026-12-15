import { useMemo } from "react";
import { useTheme } from "@/context/ThemeContext";

export interface ChartColors {
  accent: string;
  accentSoft: string;
  line: string;
  content: string;
  secondary: string;
  muted: string;
  dim: string;
  danger: string;
  warning: string;
  warningSoft: string;
  success: string;
  info: string;
  purple: string;
  canvas: string;
}

const DARK: ChartColors = {
  accent: "#2DD4BF",
  accentSoft: "#5EEAD4",
  line: "#17292F",
  content: "#F8FAFC",
  secondary: "#CBD5E1",
  muted: "#94A3B8",
  dim: "#64748B",
  danger: "#F43F5E",
  warning: "#F59E0B",
  warningSoft: "#FBBF24",
  success: "#10B981",
  info: "#3B82F6",
  purple: "#A78BFA",
  canvas: "#050B0F",
};

const LIGHT: ChartColors = {
  accent: "#0F766E",
  accentSoft: "#0D9488",
  line: "#E2E8F0",
  content: "#0F172A",
  secondary: "#334155",
  muted: "#475569",
  dim: "#64748B",
  danger: "#BE123C",
  warning: "#B45309",
  warningSoft: "#B45309",
  success: "#047857",
  info: "#2563EB",
  purple: "#6D28D9",
  canvas: "#F1F5F9",
};

/**
 * Chart palettes mirror the CSS semantic tokens in index.css.
 * They are duplicated in JS so SVG attributes and computed glows stay readable
 * in both themes without reading computed styles during render.
 */
export function useChartColors(): ChartColors {
  const { theme } = useTheme();
  return useMemo(() => (theme === "light" ? LIGHT : DARK), [theme]);
}

export function getChartColors(theme: string): ChartColors {
  return theme === "light" ? LIGHT : DARK;
}

/** Append an alpha channel to a #RRGGBB colour for SVG fills/shadows. */
export function hexWithAlpha(hex: string, alpha: number): string {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return hex;
  const channel = Math.round(Math.max(0, Math.min(1, alpha)) * 255)
    .toString(16)
    .padStart(2, "0");
  return `${hex}${channel}`;
}
