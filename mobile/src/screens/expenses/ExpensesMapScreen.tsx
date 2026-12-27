/**
 * Expenses map (Task 10): the user's geolocated expenses drawn as markers
 * on a Leaflet/OpenStreetMap canvas inside react-native-webview (see
 * expensesMapHtml.ts — no API keys in the bundle).
 *
 * Filters: a period selector (Ce mois-ci / 3 mois / 12 mois / Tout) and a
 * category chip row fed by the user's expense categories. The data comes
 * from the regular transactions list endpoint with `has_location=true`
 * (only geolocated rows ever reach the map); every page is loaded so the
 * canvas shows the full filtered set, and page 1 is served from the
 * offline read cache when the device is offline. Tapping a marker posts a
 * message back and shows the detail card under the map.
 */
import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView, type WebViewMessageEvent } from "react-native-webview";
import type { Transaction } from "../../api/types";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { useCategories } from "../../hooks/useCategories";
import { useTransactionsInfinite } from "../../hooks/useTransactions";
import { t } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";
import { formatDateFr } from "../../utils/dates";
import { formatTnd } from "../../utils/money";
import { expensesMapHtml, type ExpensePin } from "./expensesMapHtml";

type PeriodKey = "month" | "quarter" | "year" | "all";

const PERIODS: { key: PeriodKey; label: string }[] = [
  { key: "month", label: t("expensesMap.period.month") },
  { key: "quarter", label: t("expensesMap.period.quarter") },
  { key: "year", label: t("expensesMap.period.year") },
  { key: "all", label: t("expensesMap.period.all") },
];

/** Fallback map centre (Tunis) used before any pin is loaded. */
const DEFAULT_CENTER = { lat: 36.8065, lng: 10.1815 };

/** Start of the period window as an ISO date-time, or null for "Tout". */
function periodStart(period: PeriodKey): string | null {
  const now = new Date();
  if (period === "month") {
    return new Date(now.getFullYear(), now.getMonth(), 1).toISOString();
  }
  if (period === "quarter") {
    const from = new Date(now);
    from.setMonth(from.getMonth() - 3);
    return from.toISOString();
  }
  if (period === "year") {
    const from = new Date(now);
    from.setFullYear(from.getFullYear() - 1);
    return from.toISOString();
  }
  return null;
}

export function ExpensesMapScreen() {
  const { colors } = useTheme();
  const [period, setPeriod] = useState<PeriodKey>("all");
  const [categoryId, setCategoryId] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const categoriesQuery = useCategories("expense");
  const categories = categoriesQuery.data ?? [];

  const dateFrom = periodStart(period);
  const query = useTransactionsInfinite({
    type: "expense",
    hasLocation: true,
    pageSize: 100,
    ...(dateFrom !== null ? { dateFrom } : {}),
    ...(categoryId !== "" ? { categoryId } : {}),
  });

  // The map wants the whole filtered set: walk every page automatically.
  const { hasNextPage, isFetchingNextPage, isError, fetchNextPage } = query;
  useEffect(() => {
    if (hasNextPage === true && !isFetchingNextPage && !isError) {
      void fetchNextPage();
    }
  }, [hasNextPage, isFetchingNextPage, isError, fetchNextPage]);

  // Pins derive from the stable query data (not from intermediate arrays,
  // which change identity every render and would break memoization).
  const pins = useMemo<ExpensePin[]>(() => {
    const items = query.data?.pages.flatMap((page) => page.items) ?? [];
    return items
      .filter((item) => item.latitude !== null && item.longitude !== null)
      .map((item) => ({
        id: item.id,
        lat: item.latitude as number,
        lng: item.longitude as number,
        color: item.category?.color ?? colors.primary,
        title: item.note ?? item.category?.name ?? t("transactions.uncategorized"),
        amount: formatTnd(item.amount),
        date: formatDateFr(item.date),
      }));
  }, [query.data, colors.primary]);

  const expenses: Transaction[] = query.data?.pages.flatMap((page) => page.items) ?? [];
  const selected = selectedId === null ? null : (expenses.find((e) => e.id === selectedId) ?? null);

  const html = useMemo(() => expensesMapHtml(pins, DEFAULT_CENTER), [pins]);

  function onMessage(event: WebViewMessageEvent) {
    try {
      const message = JSON.parse(event.nativeEvent.data) as { type?: string; id?: string };
      if (message.type === "select" && typeof message.id === "string") {
        setSelectedId(message.id);
      }
    } catch {
      // Ignore malformed messages from the map document.
    }
  }

  return (
    <Screen scroll>
      <View style={styles.filterRow} accessibilityRole="tablist">
        {PERIODS.map(({ key, label }) => {
          const active = period === key;
          return (
            <Pressable
              key={key}
              onPress={() => {
                setPeriod(key);
                setSelectedId(null);
              }}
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

      <Text style={[styles.label, { color: colors.text }]}>{t("expensesMap.categoryLabel")}</Text>
      <View style={styles.filterRow}>
        <Pressable
          onPress={() => {
            setCategoryId("");
            setSelectedId(null);
          }}
          accessibilityRole="button"
          accessibilityLabel={t("expensesMap.category.all")}
          accessibilityState={{ selected: categoryId === "" }}
          style={[
            styles.chip,
            {
              backgroundColor: categoryId === "" ? colors.primary : colors.surface,
              borderColor: categoryId === "" ? colors.primary : colors.border,
            },
          ]}
        >
          <Text style={{ color: categoryId === "" ? colors.onPrimary : colors.text, fontSize: 13 }}>
            {t("expensesMap.category.all")}
          </Text>
        </Pressable>
        {categories.map((category) => {
          const active = categoryId === category.id;
          return (
            <Pressable
              key={category.id}
              onPress={() => {
                setCategoryId(active ? "" : category.id);
                setSelectedId(null);
              }}
              accessibilityRole="button"
              accessibilityLabel={category.name}
              accessibilityState={{ selected: active }}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? colors.primary : colors.surface,
                  borderColor: active ? colors.primary : colors.border,
                },
              ]}
            >
              <View style={[styles.categoryDot, { backgroundColor: category.color }]} />
              <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 13 }}>
                {category.name}
              </Text>
            </Pressable>
          );
        })}
      </View>

      {query.isError ? <ErrorBanner message={t("expensesMap.loadError")} /> : null}
      {query.isStale ? (
        <Text style={{ color: colors.textMuted, marginBottom: 8 }}>
          {t("expensesMap.offlineTiles")}
        </Text>
      ) : null}

      <View style={[styles.mapCard, { backgroundColor: colors.surface }]}>
        {query.isPending ? (
          <View style={styles.placeholder}>
            <ActivityIndicator color={colors.primary} />
          </View>
        ) : (
          <WebView
            source={{ html }}
            originWhitelist={["*"]}
            javaScriptEnabled
            onMessage={onMessage}
            style={styles.webview}
            testID="expenses-map-webview"
          />
        )}
      </View>

      <Text style={{ color: colors.textMuted, marginTop: 8, marginBottom: 4 }}>
        {pins.length === 0
          ? t("expensesMap.empty")
          : t("expensesMap.count").replace("{count}", String(pins.length))}
      </Text>
      <Text style={{ color: colors.textMuted, marginBottom: 4 }}>{t("expensesMap.hint")}</Text>

      {selected !== null ? <ExpenseCard expense={selected} /> : null}
    </Screen>
  );
}

function ExpenseCard({ expense }: { expense: Transaction }) {
  const { colors } = useTheme();
  return (
    <View style={[styles.card, { backgroundColor: colors.surface }]}>
      <View style={styles.cardRow}>
        <View style={styles.cardLeft}>
          <View
            style={[
              styles.categoryDot,
              { backgroundColor: expense.category?.color ?? colors.border },
            ]}
          />
          <Text style={{ color: colors.text, fontSize: 15, fontWeight: "600", flex: 1 }}>
            {expense.note ?? expense.category?.name ?? t("transactions.uncategorized")}
          </Text>
        </View>
        <Text style={{ color: colors.danger, fontWeight: "600" }}>{formatTnd(expense.amount)}</Text>
      </View>
      <Text style={{ color: colors.textMuted }}>
        {`${expense.category?.name ?? t("transactions.uncategorized")} · ${formatDateFr(expense.date)}`}
      </Text>
      {expense.latitude !== null && expense.longitude !== null ? (
        <Text style={{ color: colors.primary, marginTop: 4 }}>
          {`${expense.latitude.toFixed(4)}, ${expense.longitude.toFixed(4)}`}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  filterRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginVertical: 8 },
  label: { fontSize: 14, fontWeight: "600", marginTop: 8 },
  chip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "transparent",
  },
  categoryDot: { width: 10, height: 10, borderRadius: 5 },
  mapCard: { borderRadius: 12, overflow: "hidden", height: 380 },
  webview: { flex: 1, backgroundColor: "transparent" },
  placeholder: { flex: 1, alignItems: "center", justifyContent: "center" },
  card: { borderRadius: 12, padding: 12, marginTop: 8 },
  cardRow: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 4 },
  cardLeft: { flexDirection: "row", alignItems: "center", gap: 8, flex: 1 },
});
