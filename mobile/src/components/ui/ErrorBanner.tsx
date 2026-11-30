/** Inline error banner. */
import { StyleSheet, Text, View } from "react-native";
import { useTheme } from "../../theme/ThemeProvider";

interface ErrorBannerProps {
  message: string | null;
}

export function ErrorBanner({ message }: ErrorBannerProps) {
  const { colors } = useTheme();
  if (message === null || message.length === 0) {
    return null;
  }
  return (
    <View
      style={[styles.banner, { backgroundColor: `${colors.danger}1A`, borderColor: colors.danger }]}
      accessibilityRole="alert"
      accessibilityLabel={message}
    >
      <Text style={[styles.text, { color: colors.danger }]}>{message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  text: { fontSize: 14 },
});
