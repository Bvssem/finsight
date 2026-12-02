/** Color palettes for light and dark themes. */

export interface Palette {
  background: string;
  surface: string;
  text: string;
  textMuted: string;
  border: string;
  inputBackground: string;
  primary: string;
  onPrimary: string;
  primaryMuted: string;
  danger: string;
  onDanger: string;
  success: string;
  warning: string;
}

export const lightPalette: Palette = {
  background: "#F5F7FB",
  surface: "#FFFFFF",
  text: "#0F172A",
  textMuted: "#64748B",
  border: "#CBD5E1",
  inputBackground: "#FFFFFF",
  primary: "#2563EB",
  onPrimary: "#FFFFFF",
  primaryMuted: "#DBEAFE",
  danger: "#DC2626",
  onDanger: "#FFFFFF",
  success: "#059669",
  warning: "#D97706",
};

export const darkPalette: Palette = {
  background: "#0B1220",
  surface: "#151E31",
  text: "#E2E8F0",
  textMuted: "#94A3B8",
  border: "#2A3650",
  inputBackground: "#101A2C",
  primary: "#3B82F6",
  onPrimary: "#FFFFFF",
  primaryMuted: "#1E3A8A",
  danger: "#EF4444",
  onDanger: "#FFFFFF",
  success: "#10B981",
  warning: "#F59E0B",
};
