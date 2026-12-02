/** Home screen — analytics dashboard (French UI): summary cards, donut chart
 * of expenses by category and a stacked monthly trend chart. */
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { BarChart, PieChart } from "react-native-gifted-charts";
import { Button } from "../components/ui/Button";
import { ErrorBanner } from "../components/ui/ErrorBanner";
import { Screen } from "../components/ui/Screen";
import { useStatsSummary } from "../hooks/useStats";
import { t } from "../i18n/fr";
import type { HomeNavigationProp } from "../navigation/types";
import { useAuthStore } from "../stores/authStore";
import { useTheme } from "../theme/ThemeProvider";
import { monthLabelFr } from "../utils/dates";
import { formatBalanceTnd, formatPercentFr, formatTnd } from "../utils/money";

type PeriodMonths = 1 | 3 | 6 | 12;

const PERIODS: { months: PeriodMonths; label: string }[] = [
  { months: 1, label: t("dashboard.period.month1") },
  { months: 3, label: t("dashboard.period.month3") },
  { months: 6, label: t("dashboard.period.month6") },
  { months: 12, label: t("dashboard.period.month12") },
];

export function HomeScreen({ navigation }: { navigation: HomeNavigationProp }) {
  const { colors } = useTheme();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const logoutAllDevices = useAuthStore((state) => state.logoutAllDevices);
  const [error, setError] = useState<string | null>(null);
  const [months, setMonths] = useState<PeriodMonths>(6);

  const query = useStatsSummary(months);
  const summary = query.data;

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
    <Screen scroll style={styles.screen}>
      <Text style={[styles.welcome, { color: colors.text }]}>
        {t("home.welcome")}, {user?.fullName ?? ""}
      </Text>
      <Text style={[styles.email, { color: colors.textMuted }]}>{user?.email ?? ""}</Text>

      <View style={styles.filters} accessibilityRole="tablist">
        {PERIODS.map(({ months: value, label }) => {
          const active = months === value;
          return (
            <Pressable
              key={value}
              onPress={() => setMonths(value)}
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

      {query.isPending ? (
        <View style={styles.center} accessibilityLabel={t("common.loading")}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : query.isError || summary === undefined ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.textMuted }]}>{t("common.error")}</Text>
          <Button
            title={t("common.retry")}
            onPress={() => void query.refetch()}
            variant="secondary"
          />
        </View>
      ) : (
        <>
          <View style={styles.cards}>
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("dashboard.income")}
              </Text>
              <Text style={[styles.cardAmount, { color: colors.success }]}>
                {formatTnd(summary.totals.income)}
              </Text>
            </View>
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("dashboard.expenses")}
              </Text>
              <Text style={[styles.cardAmount, { color: colors.danger }]}>
                {formatTnd(summary.totals.expense)}
              </Text>
            </View>
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("dashboard.balance")}
              </Text>
              <Text
                style={[
                    styles.cardAmount,
                    {
                      color: Number(summary.totals.balance) < 0 ? colors.danger : colors.primary,
                    },
                  ]}
              >
                {formatBalanceTnd(summary.totals.balance)}
              </Text>
            </View>
          </View>

          <Text style={[styles.sectionTitle, { color: colors.text }]}>
            {t("dashboard.expensesByCategory")}
          </Text>
          {summary.byCategory.expense.length === 0 ? (
            <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
              {t("dashboard.noExpenses")}
            </Text>
          ) : (
            <View style={[styles.chartCard, { backgroundColor: colors.surface }]}>
              <PieChart
                data={summary.byCategory.expense.map((bucket) => ({
                  value: Number(bucket.total),
                  color: bucket.color,
                }))}
                donut
                radius={100}
                innerRadius={62}
                centerLabelComponent={() => (
                  <Text style={[styles.donutCenter, { color: colors.text }]}>
                    {formatTnd(summary.totals.expense)}
                  </Text>
                )}
              />
              <View style={styles.legend}>
                {summary.byCategory.expense.map((bucket) => (
                  <View key={bucket.categoryId ?? bucket.name} style={styles.legendRow}>
                    <View style={[styles.dot, { backgroundColor: bucket.color }]} />
                    <Text style={[styles.legendName, { color: colors.text }]} numberOfLines={1}>
                      {bucket.name}
                    </Text>
                    <Text style={[styles.legendValue, { color: colors.textMuted }]}>
                      {formatTnd(bucket.total)}
                    </Text>
                    <Text style={[styles.legendValue, { color: colors.textMuted }]}>
                      {formatPercentFr(bucket.share)}
                    </Text>
                  </View>
                ))}
              </View>
            </View>
          )}

          <Text style={[styles.sectionTitle, { color: colors.text }]}>
            {t("dashboard.monthlyTrend")}
          </Text>
          <View style={[styles.chartCard, { backgroundColor: colors.surface }]}>
            <BarChart
              stackData={summary.monthly.map((point) => ({
                stacks: [
                  { value: Number(point.income), color: colors.success },
                  { value: Number(point.expense), color: colors.danger },
                ],
                label: monthLabelFr(point.month),
              }))}
              height={170}
              barWidth={20}
              initialSpacing={10}
              spacing={14}
              noOfSections={3}
              hideRules
              yAxisThickness={0}
              xAxisThickness={1}
              xAxisLabelTextStyle={{ color: colors.textMuted, fontSize: 10 }}
              yAxisTextStyle={{ color: colors.textMuted, fontSize: 10 }}
            />
            <View style={styles.chartLegend}>
              <View style={styles.legendRow}>
                <View style={[styles.dot, { backgroundColor: colors.success }]} />
                <Text style={[styles.legendName, { color: colors.text }]}>
                  {t("dashboard.monthIncome")}
                </Text>
              </View>
              <View style={styles.legendRow}>
                <View style={[styles.dot, { backgroundColor: colors.danger }]} />
                <Text style={[styles.legendName, { color: colors.text }]}>
                  {t("dashboard.monthExpense")}
                </Text>
              </View>
            </View>
          </View>
        </>
      )}

      <Button
        title={t("home.transactionsLink")}
        onPress={() => navigation.navigate("Transactions")}
      />

      <Button
        title={t("home.budgetsLink")}
        onPress={() => navigation.navigate("Budgets")}
        variant="secondary"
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
  screen: { gap: 14 },
  welcome: { fontSize: 24, fontWeight: "700" },
  email: { fontSize: 14 },
  filters: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderRadius: 999, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 6 },
  center: { alignItems: "center", justifyContent: "center", paddingVertical: 40, gap: 10 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14 },
  cards: { flexDirection: "row", gap: 10 },
  card: { flex: 1, borderRadius: 12, padding: 12, gap: 4 },
  cardLabel: { fontSize: 12, fontWeight: "600" },
  cardAmount: { fontSize: 15, fontWeight: "700" },
  sectionTitle: { fontSize: 17, fontWeight: "700", marginTop: 4 },
  chartCard: { borderRadius: 12, padding: 14, gap: 14 },
  donutCenter: { fontSize: 15, fontWeight: "700" },
  legend: { gap: 8 },
  legendRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  legendName: { flex: 1, fontSize: 14 },
  legendValue: { fontSize: 13 },
  chartLegend: { flexDirection: "row", gap: 20 },
  actions: { gap: 10, marginTop: 8 },
});
