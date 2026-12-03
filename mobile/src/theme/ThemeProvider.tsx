/**
 * Theme provider exposing the active palette and the user's mode choice.
 *
 * The mode (system / light / dark) is persisted with expo-secure-store — the
 * only small-value store already in the dependency tree — so the preference
 * survives app restarts without adding a new dependency.
 */
import {
  createContext,
  type PropsWithChildren,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useColorScheme } from "react-native";
import * as SecureStore from "expo-secure-store";
import { darkPalette, lightPalette, type Palette } from "./colors";

export type ThemeMode = "system" | "light" | "dark";

const THEME_KEY = "finsight.theme";

interface ThemeContextValue {
  scheme: "light" | "dark";
  colors: Palette;
  mode: ThemeMode;
  setMode: (mode: ThemeMode) => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  scheme: "light",
  colors: lightPalette,
  mode: "system",
  setMode: () => {},
});

function isThemeMode(value: string | null): value is ThemeMode {
  return value === "system" || value === "light" || value === "dark";
}

export function ThemeProvider({ children }: PropsWithChildren }) {
  const systemScheme = useColorScheme();
  const [mode, setModeState] = useState<ThemeMode>("system");

  // Restore the persisted preference once on mount (best effort).
  useEffect(() => {
    let cancelled = false;
    SecureStore.getItemAsync(THEME_KEY)
      .then((stored) => {
        if (!cancelled && isThemeMode(stored)) {
          setModeState(stored);
        }
      })
      .catch(() => {
        // Preference stays "system" when storage is unavailable.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const setMode = useCallback((next: ThemeMode) => {
    setModeState(next);
    SecureStore.setItemAsync(THEME_KEY, next).catch(() => {
      // Best effort: the in-memory choice still applies for this session.
    });
  }, []);

  const scheme: "light" | "dark" =
    mode === "system" ? (systemScheme === "dark" ? "dark" : "light") : mode;

  const value = useMemo<ThemeContextValue>(
    () => ({ scheme, colors: scheme === "dark" ? darkPalette : lightPalette, mode, setMode }),
    [scheme, mode, setMode],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
