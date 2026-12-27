/**
 * Notification center (Sprint 8): budget alerts inbox with read tracking
 * and the per-user alert preferences. Task 8 adds the anomaly alerts
 * (a flagged new expense) and their own preference toggle.
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotificationSettings,
  useNotifications,
  useUpdateNotificationSettings,
} from "../../hooks/useNotifications";
import { t } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";

export function NotificationsScreen() {
  const { colors } = useTheme();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const notificationsQuery = useNotifications(unreadOnly);
  const settingsQuery = useNotificationSettings();
  const markRead = useMarkNotificationRead();
  const markAllRead = useMarkAllNotificationsRead();
  const updateSettings = useUpdateNotificationSettings();

  const notifications = notificationsQuery.data?.items ?? [];

  return (
    <Screen>
      <Text style={[styles.title, { color: colors.text }]}>{t("notifications.title")}</Text>

      <View style={styles.row}>
        <Pressable
          accessibilityRole="button"
          onPress={() => setUnreadOnly((value) => !value)}
          style={[styles.chip, { backgroundColor: unreadOnly ? colors.primary : colors.surface }]}
        >
          <Text style={{ color: unreadOnly ? colors.onPrimary : colors.text, fontSize: 13 }}>
            {t("notifications.unreadOnly")}
          </Text>
        </Pressable>
        <Button
          title={t("notifications.markAllRead")}
          onPress={() => markAllRead.mutate()}
          variant="secondary"
        />
      </View>

      {settingsQuery.data !== undefined ? (
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>
            {t("notifications.settingsTitle")}
          </Text>
          <SettingToggle
            label={t("notifications.budgetAlerts")}
            value={settingsQuery.data.budgetAlerts}
            onToggle={(next) => updateSettings.mutate({ budgetAlerts: next })}
          />
          <SettingToggle
            label={t("notifications.weeklyReport")}
            value={settingsQuery.data.weeklyReport}
            onToggle={(next) => updateSettings.mutate({ weeklyReport: next })}
          />
          <SettingToggle
            label={t("notifications.anomalyAlerts")}
            value={settingsQuery.data.anomalyAlerts}
            onToggle={(next) => updateSettings.mutate({ anomalyAlerts: next })}
          />
        </View>
      ) : null}

      {notificationsQuery.isError ? <ErrorBanner message={t("notifications.loadError")} /> : null}

      {notificationsQuery.isPending ? (
        <ActivityIndicator color={colors.primary} />
      ) : (
        <FlatList
          data={notifications}
          keyExtractor={(item) => item.id}
          ListEmptyComponent={
            <Text style={{ color: colors.textMuted, marginTop: 16 }}>
              {t("notifications.empty")}
            </Text>
          }
          renderItem={({ item }) => (
            <Pressable
              accessibilityRole="button"
              onPress={() => markRead.mutate(item.id)}
              style={[
                styles.card,
                { backgroundColor: colors.surface },
                item.readAt === null ? { borderLeftColor: colors.primary } : null,
              ]}
            >
              <View style={styles.row}>
                <Text style={[styles.cardTitle, { color: colors.text, flex: 1 }]}>
                  {item.title}
                </Text>
                {item.readAt === null ? (
                  <View style={[styles.dot, { backgroundColor: colors.primary }]} />
                ) : null}
              </View>
              <Text style={{ color: colors.textMuted }}>{item.body}</Text>
            </Pressable>
          )}
        />
      )}
    </Screen>
  );
}

function SettingToggle({
  label,
  value,
  onToggle,
}: {
  label: string;
  value: boolean;
  onToggle: (next: boolean) => void;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityState={{ checked: value }}
      onPress={() => onToggle(!value)}
      style={styles.row}
    >
      <Text style={{ color: colors.text, flex: 1 }}>{label}</Text>
      <View
        style={[styles.switchTrack, { backgroundColor: value ? colors.primary : colors.border }]}
      >
        <View
          style={[
            styles.switchThumb,
            { backgroundColor: colors.onPrimary },
            value ? { alignSelf: "flex-end" } : null,
          ]}
        />
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 22, fontWeight: "700", marginBottom: 12 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, marginVertical: 6 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "transparent",
  },
  card: {
    borderRadius: 12,
    padding: 12,
    marginVertical: 6,
    borderLeftWidth: 4,
    borderLeftColor: "transparent",
  },
  cardTitle: { fontSize: 15, fontWeight: "600", marginBottom: 4 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  switchTrack: {
    width: 44,
    height: 24,
    borderRadius: 12,
    padding: 2,
  },
  switchThumb: {
    width: 20,
    height: 20,
    borderRadius: 10,
  },
});
