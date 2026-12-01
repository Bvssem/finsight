/** Home screen — placeholder until the analytics dashboard lands (Sprint 3). */
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { Button } from "../components/ui/Button";
import { ErrorBanner } from "../components/ui/ErrorBanner";
import { Screen } from "../components/ui/Screen";
import { t } from "../i18n/fr";
import type { HomeNavigationProp } from "../navigation/types";
import { useTheme } from "../theme/ThemeProvider";
import { useAuthStore } from "../stores/authStore";

export function HomeScreen({ navigation }: { navigation: HomeNavigationProp }) {
  const { colors } = useTheme();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const logoutAllDevices = useAuthStore((state) => state.logoutAllDevices);
  const [error, setError] = useState<string | null>(null);

  const handleLogout = async () => {
    setError(null);
    try {
      await logout();
    } catch {
      setError(t("errors.default"));
    }
  };

  const handleLogoutAll = async () => {
    setError(null);
    try {
      await logoutAllDevices();
    } catch {
      setError(t("errors.default"));
    }
  };

  return (
    <Screen>
      <Text style={[styles.welcome, { color: colors.text }]}>
        {t("home.welcome")}, {user?.fullName ?? ""}
      </Text>
      <Text style={[styles.email, { color: colors.textMuted }]}>{user?.email ?? ""}</Text>

      <View style={[styles.card, { backgroundColor: colors.surface }]}>
        <Text style={[styles.cardText, { color: colors.text }]}>
          {t("home.dashboardPlaceholder")}
        </Text>
      </View>

      <Button
        title={t("home.transactionsLink")}
        onPress={() => navigation.navigate("Transactions")}
      />

      <ErrorBanner message={error} />
      <View style={styles.actions}>
        <Button title={t("home.logout")} onPress={() => void handleLogout()} variant="secondary" />
        <Button
          title={t("home.logoutAll")}
          onPress={() => void handleLogoutAll()}
          variant="danger"
        />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  welcome: { fontSize: 24, fontWeight: "700" },
  email: { fontSize: 14, marginBottom: 16 },
  card: { borderRadius: 12, padding: 16, marginBottom: 16 },
  cardText: { fontSize: 15, lineHeight: 22 },
  actions: { gap: 10, marginTop: "auto" },
});
