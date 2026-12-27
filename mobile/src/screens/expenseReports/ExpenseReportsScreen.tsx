/**
 * Expense reports list screen (notes de frais, French UI — Phase 7).
 * Status filter chips, paginated report cards with status badges, and a
 * create CTA. Pressing a card opens the detail screen.
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import type { ExpenseReportItem, ExpenseReportStatus } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Screen } from "../../components/ui/Screen";
import { useExpenseReports } from "../../hooks/useExpenseReports";
import { t } from "../../i18n/fr";
import type { ExpenseReportsNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { monthTitleFr } from "../../utils/dates";
import { formatTnd } from "../../utils/money";

type StatusFilter = "all" | ExpenseReportStatus;

const FILTERS: { key: StatusFilter; label: string }[] = [
  { key: "all", label: t("expenseReports.filter.all") },
  { key: "draft", label: t("expenseReports.filter.draft") },
  { key: "submitted", label: t("expenseReports.filter.submitted") },
  { key: "approved", label: t("expenseReports.filter.approved") },
  { key: "rejected", label: t("expenseReports.filter.rejected") },
];

/** Badge colors per status (theme-independent semantic palette). */
const STATUS_COLORS: Record<ExpenseReportStatus, string> = {
  draft: "#64748B",
  submitted: "#2563EB",
  approved: "#059669",
  rejected: "#DC2626",
};

const STATUS_LABELS: Record<ExpenseReportStatus, string> = {
  draft: t("expenseReports.status.draft"),
  submitted: t("expenseReports.status.submitted"),
  approved: t("expenseReports.status.approved"),
  rejected: t("expenseReports.status.rejected"),
};

export function statusLabel(status: ExpenseReportStatus): string {
  return STATUS_LABELS[status];
}

export function ExpenseReportsScreen({ navigation }: { navigation: ExpenseReportsNavigationProp }) {
  const { colors } = useTheme();
  const [filter, setFilter] = useState<StatusFilter>("all");

  const query = useExpenseReports(filter === "all" ? {} : { status: filter });
  const reports: ExpenseReportItem[] = query.data?.pages.flatMap((page) => page.items) ?? [];
  const hasNextPage = query.hasNextPage === true;

  return (
    <Screen scroll={false} style={styles.screen}>
      <View style={styles.filters} accessibilityRole="tablist">
        {FILTERS.map(({ key, label }) => {
          const active = filter === key;
          return (
            <Pressable
              key={key}
              onPress={() => setFilter(key)}
              accessibilityRole="button"
              accessibilityLabel={label}
              accessibilityState={{ selected: active }}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? colors.primary : colors.surface,
                  borderColor: active ? colors.primary : colors.border,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 13 }}>
                {label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <Button
        title={t("expenseReports.newReport")}
        onPress={() => navigation.navigate("ExpenseReportForm")}
      />

      {query.isPending ? (
        <View style={styles.center} accessibilityLabel={t("common.loading")}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : query.isError ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.textMuted }]}>{t("common.error")}</Text>
          <Button
            title={t("common.retry")}
            onPress={() => void query.refetch()}
            variant="secondary"
          />
        </View>
      ) : reports.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>
            {t("expenseReports.emptyTitle")}
          </Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("expenseReports.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={reports}
          keyExtractor={(item) => item.id}
          renderItem={({ item }) => (
            <Pressable
              onPress={() => navigation.navigate("ExpenseReportDetail", { reportId: item.id })}
              accessibilityRole="button"
              accessibilityLabel={item.title}
              style={[styles.card, { backgroundColor: colors.surface }]}
            >
              <View style={styles.cardHeader}>
                <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
                  {item.title}
                </Text>
                <View style={[styles.badge, { backgroundColor: STATUS_COLORS[item.status] }]}>
                  <Text style={styles.badgeText}>{statusLabel(item.status)}</Text>
                </View>
              </View>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {item.period !== null ? monthTitleFr(item.period) : t("expenseReports.noPeriod")} ·{" "}
                {t("expenseReports.count").replace("{count}", String(item.transactionCount))}
              </Text>
              <Text style={[styles.cardTotal, { color: colors.danger }]}>
                {formatTnd(item.total)}
              </Text>
            </Pressable>
          )}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          contentContainerStyle={styles.listContent}
          refreshing={query.isRefetching}
          onRefresh={() => void query.refetch()}
          ListFooterComponent={
            hasNextPage ? (
              <Button
                title={
                  query.isFetchingNextPage ? t("common.loading") : t("expenseReports.loadMore")
                }
                onPress={() => void query.fetchNextPage()}
                variant="secondary"
                disabled={query.isFetchingNextPage}
              />
            ) : undefined
          }
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 12 },
  filters: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderRadius: 999, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 6 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14, textAlign: "center" },
  listContent: { paddingTop: 4, paddingBottom: 16, flexGrow: 1 },
  card: { borderRadius: 12, padding: 14, gap: 6 },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700" },
  cardMeta: { fontSize: 13 },
  cardTotal: { fontSize: 16, fontWeight: "700" },
  separator: { height: 8 },
});
