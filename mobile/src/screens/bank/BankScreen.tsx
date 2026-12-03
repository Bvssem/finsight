/**
 * Bank screen (French UI): provider catalog, account linking (sandbox) and
 * synchronization with a per-link result summary. Unlink keeps transactions.
 */
import { useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { useAccounts } from "../../hooks/useAccounts";
import {
  useBankLinks,
  useBankProviders,
  useLinkBankAccount,
  useSyncBankLink,
  useUnlinkBankAccount,
} from "../../hooks/useBank";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import { formatDateFr } from "../../utils/dates";
import { useTheme } from "../../theme/ThemeProvider";
import type { BankLink } from "../../api/types";

export function BankScreen() {
  const { colors } = useTheme();
  const providersQuery = useBankProviders();
  const linksQuery = useBankLinks();
  const accountsQuery = useAccounts();

  const [linkError, setLinkError] = useState<string | null>(null);
  const linkMutation = useLinkBankAccount();

  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const syncMutation = useSyncBankLink();

  const [unlinkError, setUnlinkError] = useState<string | null>(null);
  const unlinkMutation = useUnlinkBankAccount();

  const providers = providersQuery.data ?? [];
  const links: BankLink[] = linksQuery.data ?? [];
  const linkableAccounts = (accountsQuery.data?.items ?? []).filter((account) => !account.archived);

  const link = async (providerId: string, accountId: string) => {
    setLinkError(null);
    try {
      await linkMutation.mutateAsync({ provider: providerId, accountId });
    } catch {
      setLinkError(mapApiErrorToFrench(linkMutation.error));
    }
  };

  const sync = async (linkId: string) => {
    setSyncError(null);
    setSyncMessage(null);
    try {
      const result = await syncMutation.mutateAsync(linkId);
      setSyncMessage(
        result.imported > 0
          ? t("bank.syncDone")
              .replace("{imported}", String(result.imported))
              .replace("{skipped}", String(result.skipped))
          : t("bank.syncEmpty"),
      );
    } catch {
      setSyncError(mapApiErrorToFrench(syncMutation.error));
    }
  };

  const unlink = async (linkId: string) => {
    setUnlinkError(null);
    try {
      await unlinkMutation.mutateAsync(linkId);
    } catch {
      setUnlinkError(mapApiErrorToFrench(unlinkMutation.error));
    }
  };

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("bank.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("bank.subtitle")}</Text>

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("bank.providersSection")}
      </Text>
      {providersQuery.isPending ? (
        <ActivityIndicator color={colors.primary} />
      ) : (
        providers.map((provider) => (
          <View key={provider.id} style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.cardHeader}>
              <Text style={[styles.cardTitle, { color: colors.text }]}>{provider.name}</Text>
              {provider.sandbox ? (
                <Text style={[styles.badge, { color: colors.warning }]}>sandbox</Text>
              ) : null}
            </View>
            {linkableAccounts.length === 0 ? (
              <Text style={[styles.hint, { color: colors.textMuted }]}>
                {t("bank.noLinks")}
              </Text>
            ) : (
              linkableAccounts.map((account) => {
                const alreadyLinked = links.some(
                  (existing) =>
                    existing.provider === provider.id && existing.account?.id === account.id,
                );
                return (
                  <Button
                    key={account.id}
                    title={`${t("bank.linkAction")} · ${account.name}`}
                    onPress={() => void link(provider.id, account.id)}
                    loading={
                      linkMutation.isPending &&
                      linkMutation.variables?.accountId === account.id
                    }
                    disabled={alreadyLinked}
                    variant="secondary"
                  />
                );
              })
            )}
          </View>
        ))
      )}
      <ErrorBanner message={linkError} />

      <Text style={[styles.section, { color: colors.primary }]}>{t("bank.linksSection")}</Text>
      {syncMessage ? (
        <Text style={[styles.success, { color: colors.success }]}>{syncMessage}</Text>
      ) : null}
      <ErrorBanner message={syncError} />
      <ErrorBanner message={unlinkError} />

      {linksQuery.isPending ? (
        <ActivityIndicator color={colors.primary} />
      ) : links.length === 0 ? (
        <Text style={[styles.hint, { color: colors.textMuted }]}>{t("bank.noLinks")}</Text>
      ) : (
        links.map((item) => (
          <View key={item.id} style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.cardHeader}>
              <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
                {item.account?.name ?? item.id} · {item.provider}
              </Text>
            </View>
            <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
              {item.lastSyncedAt
                ? t("bank.lastSync").replace("{date}", formatDateFr(item.lastSyncedAt))
                : t("bank.neverSynced")}
            </Text>
            <View style={styles.actions}>
              <Button
                title={t("bank.sync")}
                onPress={() => void sync(item.id)}
                loading={syncMutation.isPending && syncMutation.variables === item.id}
              />
              <Button
                title={t("bank.unlink")}
                onPress={() => void unlink(item.id)}
                loading={unlinkMutation.isPending && unlinkMutation.variables === item.id}
                variant="danger"
              />
            </View>
          </View>
        ))
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  hint: { fontSize: 14 },
  success: { fontSize: 13, fontWeight: "600" },
  card: { borderRadius: 12, padding: 14, gap: 8 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { fontSize: 12, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
  actions: { flexDirection: "row", gap: 10 },
});
