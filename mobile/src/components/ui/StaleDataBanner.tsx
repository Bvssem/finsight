/** Amber banner shown when the screen serves offline-cached data (Phase 5). */
import { StyleSheet, Text, View } from "react-native";
import { t } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";
import { formatDateFr } from "../../utils/dates";

interface StaleDataBannerProps {
  /** Epoch milliseconds — when the cached payload was fetched. */
  cachedAt: number | null;
}

export function StaleDataBanner({ cachedAt }: StaleDataBannerProps) {
  const { colors } = useTheme();
  if (cachedAt === null) {
    return null;
  }
  const label = `${t("offline.banner")} ${formatDateFr(new Date(cachedAt).toISOString())}`;
  return (
    <View
      style={[
        styles.banner,
        { backgroundColor: `${colors.warning}1A`, borderColor: colors.warning },
      ]}
      accessibilityRole="alert"
      accessibilityLabel={label}
    >
      <Text style={[styles.text, { color: colors.warning }]}>{label}</Text>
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
