/** Theme provider exposing the active palette (light/dark). */
import { createContext, type PropsWithChildren, useContext, useMemo } from "react";
import { useColorScheme } from "react-native";
import { darkPalette, lightPalette, type Palette } from "./colors";

interface ThemeContextValue {
  scheme: "light" | "dark";
  colors: Palette;
}

const ThemeContext = createContext<ThemeContextValue>({
  scheme: "light",
  colors: lightPalette,
});

export function ThemeProvider({ children }: PropsWithChildren) {
  const systemScheme = useColorScheme();
  const scheme: "light" | "dark" = systemScheme === "dark" ? "dark" : "light";

  const value = useMemo<ThemeContextValue>(
    () => ({ scheme, colors: scheme === "dark" ? darkPalette : lightPalette }),
    [scheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
