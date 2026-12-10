/**
 * Accounting screen (French UI): year navigator with the income statement,
 * the balance sheet and the quarterly VAT grid, plus the Excel exports.
 * Phase 6: the trial balance (balance générale) section + its export, and
 * the offline banner.
 */
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { StaleDataBanner } from "../../components/ui/StaleDataBanner";
import {
  useBalanceSheet,
  useExportAccountingXlsx,
  useIncomeStatement,
  useTrialBalance,
  useVatSummary,
} from "../../hooks/useAccounting";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import { currentMonthKey } from "../../utils/dates";
import { formatTnd } from "../../utils/money";
import { useTheme } from "../../theme/ThemeProvider";

export function AccountingScreen() {
  const { colors } = useTheme();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  /** Bilan: December of past years, the current month for the running year. */
  const bilanMonth = year < now.getFullYear() ? `${year}-12` : currentMonthKey();

  const incomeQuery = useIncomeStatement(year);
  const balanceQuery = useBalanceSheet(bilanMonth);
  const vatQuery = useVatSummary(year);
  const trialQuery = useTrialBalance(bilanMonth);

  const exportMutation = useExportAccountingXlsx();
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportDone, setExportDone] = useState<string | null>(null);

  const exportXlsx = async (kind: "bilan" | "resultat" | "tva" | "balance") => {
    setExportError(null);
    setExportDone(null);
    try {
      const filename = await exportMutation.mutateAsync({
        kind,
        year,
        month: kind === "bilan" || kind === "balance" ? bilanMonth : undefined,
      });
      setExportDone(t("accounting.exportDone").replace("{filename}", filename));
    } catch {
      setExportError(mapApiErrorToFrench(exportMutation.error));
    }
  };

  const net = incomeQuery.data?.totals.net ?? "0.000";
  const netColor = Number(net) < 0 ? colors.danger : colors.success;

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("accounting.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("accounting.subtitle")}</Text>

      <StaleDataBanner
        cachedAt={
          incomeQuery.cachedAt ??
          balanceQuery.cachedAt ??
          vatQuery.cachedAt ??
          trialQuery.cachedAt ??
          null
        }
      />

      <View style={styles.yearRow}>
        <Pressable
          onPress={() => setYear((current) => current - 1)}
          accessibilityRole="button"
          accessibilityLabel={t("accounting.previousYear")}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>‹</Text>
        </Pressable>
        <Text style={[styles.yearTitle, { color: colors.text }]}>{year}</Text>
        <Pressable
          onPress={() => setYear((current) => current + 1)}
          accessibilityRole="button"
          accessibilityLabel={t("accounting.nextYear")}
          disabled={year >= now.getFullYear()}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>›</Text>
        </Pressable>
      </View>

      {incomeQuery.isPending ||
      balanceQuery.isPending ||
      vatQuery.isPending ||
      trialQuery.isPending ? (
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : incomeQuery.isError ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.textMuted }]}>{t("common.error")}</Text>
          <Button
            title={t("common.retry")}
            onPress={() => void incomeQuery.refetch()}
            variant="secondary"
          />
        </View>
      ) : (
        <>
          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.resultSection")}
          </Text>
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.income")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.success }]}>
                {formatTnd(incomeQuery.data?.totals.income ?? "0.000")}
              </Text>
            </View>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.expenses")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.danger }]}>
                {formatTnd(incomeQuery.data?.totals.expenses ?? "0.000")}
              </Text>
            </View>
            <View style={[styles.divider, { backgroundColor: colors.border }]} />
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabelBold, { color: colors.text }]}>
                {t("accounting.netResult")}
              </Text>
              <Text style={[styles.cardValue, { color: netColor }]}>{formatTnd(net)}</Text>
            </View>
          </View>

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.balanceSection")}
          </Text>
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.totalAssets")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(balanceQuery.data?.totals.assets ?? "0.000")}
              </Text>
            </View>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.totalLiabilitiesEquity")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(balanceQuery.data?.totals.liabilitiesAndEquity ?? "0.000")}
              </Text>
            </View>
            <Text style={[styles.balancedBadge, { color: colors.success }]}>
              {balanceQuery.data?.balanced ? t("accounting.balanced") : t("accounting.unbalanced")}
            </Text>
          </View>

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.trialBalanceSection")}
          </Text>
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.totalDebit")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(trialQuery.data?.totals.debit ?? "0.000")}
              </Text>
            </View>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.totalCredit")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(trialQuery.data?.totals.credit ?? "0.000")}
              </Text>
            </View>
            <Text
              style={[
                styles.balancedBadge,
                { color: trialQuery.data?.balanced ? colors.success : colors.danger },
              ]}
            >
              {trialQuery.data?.balanced
                ? t("accounting.trialBalanced")
                : t("accounting.unbalanced")}
            </Text>
          </View>

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.vatSection")}
          </Text>
          {(vatQuery.data?.quarters ?? []).map((quarter) => (
            <View key={quarter.quarter} style={[styles.card, { backgroundColor: colors.surface }]}>
              <View style={styles.resultRow}>
                <Text style={[styles.cardLabelBold, { color: colors.text }]}>
                  T{quarter.quarter}
                </Text>
                <Text style={[styles.cardValue, { color: colors.text }]}>
                  {formatTnd(quarter.payable)}
                </Text>
              </View>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {t("accounting.vatCollected").replace("{amount}", formatTnd(quarter.collected))}
                {" · "}
                {t("accounting.vatDeductible").replace("{amount}", formatTnd(quarter.deductible))}
              </Text>
            </View>
          ))}
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabelBold, { color: colors.text }]}>
                {t("accounting.vatYear")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(vatQuery.data?.totals.payable ?? "0.000")}
              </Text>
            </View>
          </View>

          <Button
            title={t("accounting.exportIncome")}
            onPress={() => void exportXlsx("resultat")}
            loading={exportMutation.isPending && exportMutation.variables?.kind === "resultat"}
          />
          <Button
            title={t("accounting.exportBalance")}
            onPress={() => void exportXlsx("bilan")}
            loading={exportMutation.isPending && exportMutation.variables?.kind === "bilan"}
            variant="secondary"
          />
          <Button
            title={t("accounting.exportVat")}
            onPress={() => void exportXlsx("tva")}
            loading={exportMutation.isPending && exportMutation.variables?.kind === "tva"}
            variant="secondary"
          />
          <Button
            title={t("accounting.exportTrialBalance")}
            onPress={() => void exportXlsx("balance")}
            loading={exportMutation.isPending && exportMutation.variables?.kind === "balance"}
            variant="secondary"
          />
          <ErrorBanner message={exportError} />
          {exportDone !== null ? (
            <Text style={[styles.success, { color: colors.success }]}>{exportDone}</Text>
          ) : null}
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  yearRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 16 },
  arrow: {
    width: 44,
    height: 44,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  arrowText: { fontSize: 24, fontWeight: "700" },
  yearTitle: { fontSize: 18, fontWeight: "700", minWidth: 80, textAlign: "center" },
  center: { alignItems: "center", paddingVertical: 32, gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  card: { borderRadius: 12, padding: 14, gap: 8 },
  resultRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  cardLabel: { fontSize: 14 },
  cardLabelBold: { fontSize: 14, fontWeight: "700" },
  cardValue: { fontSize: 15, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
  divider: { height: 1 },
  balancedBadge: { fontSize: 12, fontWeight: "700", textAlign: "center" },
  success: { fontSize: 13, fontWeight: "600" },
});
