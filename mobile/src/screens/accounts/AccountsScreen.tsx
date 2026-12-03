/**
 * Accounts screen (French UI): total balance card, account cards with live
 * TND balances (entity chip, type label, archived section) and links to the
 * account form and the entities management screen.
 */
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import type { Account } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Screen } from "../../components/ui/Screen";
import { useAccounts } from "../../hooks/useAccounts";
import { t } from "../../i18n/fr";
import type { AccountsNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { formatBalanceTnd } from "../../utils/money";

function typeLabel(type: Account["type"]): string {
  return t(`accounts.type.${type}`);
}

/** Sum of the non-archived balances (signed, exact display string). */
function totalBalance(accounts: Account[]): number {
  return accounts
    .filter((account) => !account.archived)
    .reduce((sum, account) => sum + Number(account.balance), 0);
}

export function AccountsScreen({ navigation }: { navigation: AccountsNavigationProp }) {
  const { colors } = useTheme();
  // Archived accounts ride along: the list shows them in a separate section.
  const query = useAccounts(true);
  const accounts: Account[] = query.data?.items ?? [];
  const active = accounts.filter((account) => !account.archived);
  const archived = accounts.filter((account) => account.archived);

  const renderItem = ({ item }: { item: Account }) => (
    <Pressable
      onPress={() => navigation.navigate("AccountForm", { accountId: item.id })}
      accessibilityRole="button"
      accessibilityLabel={`${item.name} — ${formatBalanceTnd(item.balance)}`}
      style={[styles.card, { backgroundColor: colors.surface, opacity: item.archived ? 0.6 : 1 }]}
    >
      <View style={styles.cardHeader}>
        <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
          {item.name}
        </Text>
        {item.archived ? (
          <View style={[styles.badge, { backgroundColor: colors.warning }]}>
            <Text style={styles.badgeText}>{t("accounts.archived")}</Text>
          </View>
        ) : null}
      </View>
      <Text style={[styles.cardSubtitle, { color: colors.textMuted }]} numberOfLines={1}>
        {typeLabel(item.type)}
        {item.entity !== null ? ` · ${item.entity.name}` : ""}
      </Text>
      <Text
        style={[
          styles.cardAmount,
          { color: Number(item.balance) < 0 ? colors.danger : colors.primary },
        ]}
      >
        {formatBalanceTnd(item.balance)}
      </Text>
    </Pressable>
  );

  return (
    <Screen scroll={false} style={styles.screen}>
      <View style={[styles.totalCard, { backgroundColor: colors.primary }]}>
        <Text style={styles.totalLabel}>{t("accounts.totalBalance")}</Text>
        <Text style={styles.totalAmount}>{formatBalanceTnd(totalBalance(accounts))}</Text>
      </View>

      <View style={styles.actions}>
        <Button
          title={t("accounts.add")}
          onPress={() => navigation.navigate("AccountForm")}
        />
        <Button
          title={t("accounts.manageEntities")}
          onPress={() => navigation.navigate("Entities")}
          variant="secondary"
        />
      </View>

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
      ) : active.length === 0 && archived.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>
            {t("accounts.emptyTitle")}
          </Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("accounts.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={[...active, ...archived]}
          keyExtractor={(item) => item.id}
          renderItem={renderItem}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          ListHeaderComponent={
            archived.length > 0 ? (
              <Text style={[styles.sectionTitle, { color: colors.textMuted }]}>
                {t("accounts.archivedSection")}
              </Text>
            ) : undefined
          }
          contentContainerStyle={styles.listContent}
          refreshing={query.isRefetching}
          onRefresh={() => void query.refetch()}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 12 },
  totalCard: { borderRadius: 12, padding: 16, gap: 4 },
  totalLabel: { color: "#FFFFFF", fontSize: 13, fontWeight: "600" },
  totalAmount: { color: "#FFFFFF", fontSize: 26, fontWeight: "700" },
  actions: { gap: 8 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14, textAlign: "center" },
  sectionTitle: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginBottom: 8 },
  listContent: { paddingTop: 4, paddingBottom: 16, flexGrow: 1 },
  card: { borderRadius: 12, padding: 14, gap: 6 },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  badgeText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700" },
  cardSubtitle: { fontSize: 13 },
  cardAmount: { fontSize: 18, fontWeight: "700" },
  separator: { height: 8 },
});
