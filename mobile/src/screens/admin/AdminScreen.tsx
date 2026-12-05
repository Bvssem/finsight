/**
 * Admin console (Sprint 8): platform statistics, user administration and
 * the audit trail. Only reachable for the admin role (guarded by the
 * backend; the entry point in Settings is role-gated client-side).
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import {
  useAdminAudit,
  useAdminStats,
  useAdminUsers,
  useDeleteAdminUser,
  useSetAdminUserActive,
  useSetAdminUserRole,
} from "../../hooks/useAdmin";
import { t } from "../../i18n/fr";
import { useAuthStore } from "../../stores/authStore";
import { useTheme } from "../../theme/ThemeProvider";

type Tab = "stats" | "users" | "audit";

export function AdminScreen() {
  const { colors } = useTheme();
  const currentUser = useAuthStore((state) => state.user);
  const [tab, setTab] = useState<Tab>("stats");

  return (
    <Screen>
      <Text style={[styles.title, { color: colors.text }]}>{t("admin.title")}</Text>

      <View style={styles.row}>
        {(["stats", "users", "audit"] as const).map((candidate) => (
          <Button
            key={candidate}
            title={t(`admin.tab.${candidate}`)}
            onPress={() => setTab(candidate)}
            variant={tab === candidate ? "primary" : "secondary"}
          />
        ))}
      </View>

      {tab === "stats" ? <StatsPanel /> : null}
      {tab === "users" ? <UsersPanel currentUserId={currentUser?.id ?? ""} /> : null}
      {tab === "audit" ? <AuditPanel /> : null}
    </Screen>
  );
}

function StatsPanel() {
  const { colors } = useTheme();
  const statsQuery = useAdminStats(true);

  if (statsQuery.isPending) return <ActivityIndicator color={colors.primary} />;
  if (statsQuery.isError) return <ErrorBanner message={t("admin.loadError")} />;

  const stats = statsQuery.data;
  const rows: [string, string][] = [
    [t("admin.stats.usersTotal"), String(stats.users.total)],
    [t("admin.stats.usersActive"), String(stats.users.active)],
    [t("admin.stats.usersAdmins"), String(stats.users.admins)],
    [t("admin.stats.usersNew"), String(stats.users.newLast30Days)],
    [t("admin.stats.transactions"), String(stats.transactions)],
    [t("admin.stats.budgets"), String(stats.budgets)],
    [t("admin.stats.imports"), String(stats.imports)],
    [t("admin.stats.journalEntries"), String(stats.journalEntries)],
    [t("admin.stats.assets"), String(stats.assets)],
    [t("admin.stats.auditEntries"), String(stats.auditEntries)],
  ];

  return (
    <View style={[styles.card, { backgroundColor: colors.surface }]}>
      {rows.map(([label, value]) => (
        <View key={label} style={styles.statRow}>
          <Text style={{ color: colors.textMuted, flex: 1 }}>{label}</Text>
          <Text style={{ color: colors.text, fontWeight: "700" }}>{value}</Text>
        </View>
      ))}
    </View>
  );
}

function UsersPanel({ currentUserId }: { currentUserId: string }) {
  const { colors } = useTheme();
  const usersQuery = useAdminUsers("", true);
  const setRole = useSetAdminUserRole();
  const setActive = useSetAdminUserActive();
  const deleteUser = useDeleteAdminUser();
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const confirmDelete = async (userId: string) => {
    setDeleteError(null);
    try {
      await deleteUser.mutateAsync(userId);
      setConfirmingId(null);
    } catch {
      setDeleteError(t("admin.loadError"));
    }
  };

  if (usersQuery.isPending) return <ActivityIndicator color={colors.primary} />;
  if (usersQuery.isError) return <ErrorBanner message={t("admin.loadError")} />;

  return (
    <View>
      <FlatList
        data={usersQuery.data.items}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.row}>
              <Text style={[styles.cardTitle, { color: colors.text, flex: 1 }]}>
                {item.fullName}
              </Text>
              <Text style={{ color: item.isActive ? colors.success : colors.danger, fontSize: 12 }}>
                {item.isActive ? t("admin.active") : t("admin.disabled")}
              </Text>
            </View>
            <Text style={{ color: colors.textMuted, fontSize: 13 }}>{item.email}</Text>
            <Text style={{ color: colors.textMuted, fontSize: 13 }}>
              {`${t("admin.role")}: ${item.role} · ${item.transactionCount} ${t("admin.transactions")}`}
            </Text>
            {item.id !== currentUserId ? (
              <>
                <View style={styles.row}>
                  <Button
                    title={item.role === "admin" ? t("admin.demote") : t("admin.promote")}
                    onPress={() =>
                      setRole.mutate({
                        userId: item.id,
                        role: item.role === "admin" ? "user" : "admin",
                      })
                    }
                    variant="secondary"
                  />
                  <Button
                    title={item.isActive ? t("admin.disable") : t("admin.enable")}
                    onPress={() => setActive.mutate({ userId: item.id, isActive: !item.isActive })}
                    variant="secondary"
                  />
                </View>
                {confirmingId === item.id ? (
                  <View style={[styles.card, { backgroundColor: colors.surface }]}>
                    <Text style={[styles.cardTitle, { color: colors.text }]}>
                      {t("admin.deleteConfirmTitle")}
                    </Text>
                    <Text style={{ color: colors.textMuted, fontSize: 13 }}>
                      {t("admin.deleteConfirmWarning")}
                    </Text>
                    <View style={styles.row}>
                      <Button
                        title={t("admin.deleteConfirmYes")}
                        onPress={() => void confirmDelete(item.id)}
                        loading={deleteUser.isPending}
                        variant="danger"
                      />
                      <Button
                        title={t("admin.deleteConfirmNo")}
                        onPress={() => setConfirmingId(null)}
                        variant="secondary"
                      />
                    </View>
                  </View>
                ) : (
                  <Button
                    title={t("admin.delete")}
                    onPress={() => setConfirmingId(item.id)}
                    variant="danger"
                  />
                )}
              </>
            ) : (
              <Text style={{ color: colors.textMuted, fontSize: 12 }}>{t("admin.selfNote")}</Text>
            )}
          </View>
        )}
      />
      <ErrorBanner message={deleteError} />
    </View>
  );
}

function AuditPanel() {
  const { colors } = useTheme();
  const auditQuery = useAdminAudit("", true);

  if (auditQuery.isPending) return <ActivityIndicator color={colors.primary} />;
  if (auditQuery.isError) return <ErrorBanner message={t("admin.loadError")} />;

  return (
    <FlatList
      data={auditQuery.data.items}
      keyExtractor={(item) => item.id}
      ListEmptyComponent={
        <Text style={{ color: colors.textMuted, marginTop: 12 }}>{t("admin.auditEmpty")}</Text>
      }
      renderItem={({ item }) => (
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>{item.action}</Text>
          <Text style={{ color: colors.textMuted, fontSize: 13 }}>
            {item.ts}
            {item.userId !== null ? ` · ${item.userId}` : ""}
          </Text>
        </View>
      )}
    />
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 22, fontWeight: "700", marginBottom: 12 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, marginVertical: 6, flexWrap: "wrap" },
  card: { borderRadius: 12, padding: 12, marginVertical: 6 },
  cardTitle: { fontSize: 15, fontWeight: "600", marginBottom: 2 },
  statRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 6,
  },
});
