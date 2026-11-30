/** Full-screen themed container with safe-area insets. */
import type { PropsWithChildren } from "react";
import { ScrollView, StyleSheet, type StyleProp, type ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useTheme } from "../../theme/ThemeProvider";

interface ScreenProps extends PropsWithChildren {
  /** Enable vertical scrolling (forms, lists). */
  scroll?: boolean;
  style?: StyleProp<ViewStyle>;
}

export function Screen({ children, scroll = false, style }: ScreenProps) {
  const { colors } = useTheme();
  const base: StyleProp<ViewStyle> = [{ flex: 1, backgroundColor: colors.background }, style];

  if (!scroll) {
    return (
      <SafeAreaView style={[base, styles.padding]} edges={["top", "bottom", "left", "right"]}>
        {children}
      </SafeAreaView>
    );
  }
  return (
    <SafeAreaView style={base} edges={["top", "bottom", "left", "right"]}>
      <ScrollView
        style={styles.flex}
        contentContainerStyle={[styles.padding, styles.scrollContent]}
        keyboardShouldPersistTaps="handled"
      >
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  padding: { padding: 20 },
  scrollContent: { flexGrow: 1 },
});
