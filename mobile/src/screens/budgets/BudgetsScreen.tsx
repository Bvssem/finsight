/**
 * Budgets list screen (French UI): month navigator with ‹ › arrows, budget
 * cards with progress bars (spent vs limit) and state badges. Tapping a card
 * opens the edit form; the add button opens the creation form seeded with
 * the displayed month.
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import type { Budget } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Screen } from "../../components/ui/Screen";
import { useBudgets } from "../../hooks/useBudgets";
import { t } from "../../i18n/fr";
import type { BudgetsNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { currentMonthKey, monthTitleFr, monthsAheadKey, monthsAgoKey } from "../../utils/dates";
import { formatBalanceTnd, formatTnd } from "../../utils/money";

/** Mirror of the backend month window (24 months back, 12 ahead). */
const EARLIEST_MONTH = monthsAgoKey(24);
const LATEST_MONTH = monthsAheadKey(12);

export function BudgetsScreen({ navigation }: { navigation: BudgetsNavigationProp }) {
  const { colors } = useTheme();
  const [month, setMonth] = useState(currentMonthKey());

  const query = useBudgets(month);
  const budgets: Budget[] = query.data?.items ?? [];

  const stateColor = (state: Budget["state"]) =>
    state === "exceeded" ? colors.danger : state === "warning" ? colors.warning : colors.success;

  return (
    <Screen scroll={false} style={styles.screen}>
      <View style={styles.monthRow}>
        <Pressable
          onPress={() => setMonth((current) => shiftBack(current))}
          accessibilityRole="button"
          accessibilityLabel={t("budgets.previousMonth")}
          disabled={month <= EARLIEST_MONTH}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>‹</Text>
        </Pressable>
        <Text style={[styles.monthTitle, { color: colors.text }]}>{monthTitleFr(month)}</Text>
        <Pressable
          onPress={() => setMonth((current) => shiftForward(current))}
          accessibilityRole="button"
          accessibilityLabel={t("budgets.nextMonth")}
          disabled={month >= LATEST_MONTH}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>›</Text>
        </Pressable>
      </View>

      <Button
        title={t("budgets.add")}
        onPress={() => navigation.navigate("BudgetForm", { month })}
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
      ) : budgets.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>{t("budgets.emptyTitle")}</Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("budgets.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={budgets}
          keyExtractor={(item) => item.id}
          renderItem={({ item }) => (
            <Pressable
              onPress={() => navigation.navigate("BudgetForm", { budgetId: item.id })}
              accessibilityRole="button"
              accessibilityLabel={
                (item.category?.name ?? t("budgets.total")) +
                ` — ${t("budgets.spent")} ${item.spent} / ${item.amountLimit}`
              }
              style={[styles.card, { backgroundColor: colors.surface }]}
            >
              <View style={styles.cardHeader}>
                <View
                  style={[styles.dot, { backgroundColor: item.category?.color ?? colors.primary }]}
                />
                <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
                  {item.category?.name ?? t("budgets.total")}
                </Text>
                <View style={[styles.badge, { backgroundColor: stateColor(item.state) }]}>
                  <Text style={styles.badgeText}>{t(`budgets.state.${item.state}`)}</Text>
                </View>
              </View>

              <View style={styles.track}>
                <View
                  style={[
                    styles.fill,
                    {
                      width: `${Math.min(item.percentage * 100, 100)}%`,
                      backgroundColor: stateColor(item.state),
                    },
                  ]}
                />
              </View>

              <View style={styles.amounts}>
                <Text style={[styles.amount, { color: colors.textMuted }]}>
                  {t("budgets.spent")} {formatTnd(item.spent)} / {formatTnd(item.amountLimit)}
                </Text>
                <Text style={[styles.amount, { color: stateColor(item.state) }]}>
                  {t("budgets.remaining")} {formatBalanceTnd(item.remaining)}
                </Text>
              </View>
            </Pressable>
          )}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          contentContainerStyle={styles.listContent}
          refreshing={query.isRefetching}
          onRefresh={() => void query.refetch()}
        />
      )}
    </Screen>
  );
}

/** Clamp helpers keep the navigator inside the backend's month window. */
function shiftBack(month: string): string {
  return month <= EARLIEST_MONTH ? month : previous(month);
}

function shiftForward(month: string): string {
  return month >= LATEST_MONTH ? month : next(month);
}

function previous(monthKey: string): string {
  const [year, mon] = monthKey.split("-").map(Number);
  return formatKey(year * 12 + (mon - 1) - 1);
}

function next(monthKey: string): string {
  const [year, mon] = monthKey.split("-").map(Number);
  return formatKey(year * 12 + (mon - 1) + 1);
}

function formatKey(total: number): string {
  const year = Math.floor(total / 12);
  const month = (total % 12) + 1;
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
}

const styles = StyleSheet.create({
  screen: { gap: 12 },
  monthRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 16 },
  arrow: {
    width: 44,
    height: 44,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  arrowText: { fontSize: 24, lineHeight: 28, fontWeight: "600" },
  monthTitle: { fontSize: 18, fontWeight: "700", minWidth: 150, textAlign: "center" },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14, textAlign: "center" },
  listContent: { paddingTop: 4, paddingBottom: 16, flexGrow: 1 },
  card: { borderRadius: 12, padding: 14, gap: 10 },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  badgeText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700" },
  track: { height: 8, borderRadius: 4, backgroundColor: "#CBD5E1", overflow: "hidden" },
  fill: { height: "100%", borderRadius: 4 },
  amounts: { flexDirection: "row", justifyContent: "space-between", gap: 8 },
  amount: { fontSize: 13, flexShrink: 1 },
  separator: { height: 8 },
});
