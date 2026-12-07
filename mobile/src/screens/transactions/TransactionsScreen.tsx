/** Transactions list screen (French UI): filter chips, paginated rows, add CTA. */
import { useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import type { Transaction } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Screen } from "../../components/ui/Screen";
import { StaleDataBanner } from "../../components/ui/StaleDataBanner";
import { useTransactionsInfinite } from "../../hooks/useTransactions";
import { t } from "../../i18n/fr";
import type { TransactionsNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { formatDateFr } from "../../utils/dates";
import { formatSignedTnd } from "../../utils/money";

type TypeFilter = "all" | "expense" | "income";

const FILTERS: { key: TypeFilter; label: string }[] = [
  { key: "all", label: t("transactions.filter.all") },
  { key: "expense", label: t("transactions.filter.expense") },
  { key: "income", label: t("transactions.filter.income") },
];

export function TransactionsScreen({ navigation }: { navigation: TransactionsNavigationProp }) {
  const { colors } = useTheme();
  const [filter, setFilter] = useState<TypeFilter>("all");

  const query = useTransactionsInfinite(filter === "all" ? {} : { type: filter });
  const transactions: Transaction[] = query.data?.pages.flatMap((page) => page.items) ?? [];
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
        title={t("transactions.add")}
        onPress={() => navigation.navigate("TransactionForm")}
      />

      <StaleDataBanner cachedAt={query.cachedAt} />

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
      ) : transactions.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>
            {t("transactions.emptyTitle")}
          </Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("transactions.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={transactions}
          keyExtractor={(item) => item.id}
          renderItem={({ item }) => (
            <View style={[styles.row, { backgroundColor: colors.surface }]}>
              <View
                style={[styles.dot, { backgroundColor: item.category?.color ?? colors.border }]}
              />
              <View style={styles.rowTexts}>
                <Text style={[styles.rowTitle, { color: colors.text }]} numberOfLines={1}>
                  {item.note ?? item.category?.name ?? t("transactions.uncategorized")}
                </Text>
                <Text style={[styles.rowSubtitle, { color: colors.textMuted }]}>
                  {formatDateFr(item.date)}
                  {item.note !== null && item.category !== null ? ` · ${item.category.name}` : ""}
                  {item.account !== null ? ` · ${item.account.name}` : ""}
                </Text>
              </View>
              <Text
                style={[
                  styles.rowAmount,
                  { color: item.type === "expense" ? colors.danger : colors.success },
                ]}
              >
                {formatSignedTnd(item.amount, item.type)}
              </Text>
            </View>
          )}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          contentContainerStyle={styles.listContent}
          refreshing={query.isRefetching}
          onRefresh={() => void query.refetch()}
          ListFooterComponent={
            hasNextPage ? (
              <Button
                title={query.isFetchingNextPage ? t("common.loading") : t("transactions.loadMore")}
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
  filters: { flexDirection: "row", gap: 8 },
  chip: { borderRadius: 999, borderWidth: 1, paddingHorizontal: 14, paddingVertical: 7 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14, textAlign: "center" },
  listContent: { paddingTop: 4, paddingBottom: 16, flexGrow: 1 },
  row: {
    borderRadius: 12,
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  dot: { width: 10, height: 10, borderRadius: 5 },
  rowTexts: { flex: 1, gap: 2 },
  rowTitle: { fontSize: 15, fontWeight: "600" },
  rowSubtitle: { fontSize: 13 },
  rowAmount: { fontSize: 15, fontWeight: "700" },
  separator: { height: 8 },
});
