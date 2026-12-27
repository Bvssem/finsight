/**
 * Accounting screen (French UI): year navigator with the income statement,
 * the balance sheet and the quarterly VAT grid, plus the Excel and PDF
 * exports. Phase 6: the trial balance (balance générale) section, the
 * configurable VAT rates editor, and the offline banner.
 */
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { StaleDataBanner } from "../../components/ui/StaleDataBanner";
import { TextField } from "../../components/ui/TextField";
import {
  useBalanceSheet,
  useExportAccountingPdf,
  useExportAccountingXlsx,
  useIncomeStatement,
  useCashFlow,
  useTrialBalance,
  useUpdateVatRates,
  useVatRates,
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
  const cashFlowQuery = useCashFlow(bilanMonth);

  const exportMutation = useExportAccountingXlsx();
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportDone, setExportDone] = useState<string | null>(null);

  // Phase 6: configurable VAT rates (draft state until saved).
  const vatRatesQuery = useVatRates();
  const updateRatesMutation = useUpdateVatRates();
  const [ratesDraft, setRatesDraft] = useState<number[] | null>(null);
  const [ratesError, setRatesError] = useState<string | null>(null);
  const [ratesDone, setRatesDone] = useState<string | null>(null);
  const [newRate, setNewRate] = useState("");
  const draftRates = ratesDraft ?? vatRatesQuery.data ?? [7, 13, 19];

  const removeRate = (rate: number) => {
    setRatesDone(null);
    setRatesDraft(draftRates.filter((item) => item !== rate));
  };

  const addRate = () => {
    setRatesError(null);
    setRatesDone(null);
    const parsed = Number.parseInt(newRate, 10);
    if (!Number.isInteger(parsed) || parsed < 1 || parsed > 100) {
      setRatesError(t("accounting.vatRatesError"));
      return;
    }
    if (draftRates.includes(parsed)) {
      setNewRate("");
      return;
    }
    if (draftRates.length >= 8) {
      setRatesError(t("accounting.vatRatesError"));
      return;
    }
    setRatesDraft([...draftRates, parsed].sort((a, b) => a - b));
    setNewRate("");
  };

  const saveRates = async () => {
    setRatesError(null);
    setRatesDone(null);
    try {
      await updateRatesMutation.mutateAsync(draftRates);
      setRatesDone(t("accounting.vatRatesSaved"));
    } catch {
      setRatesError(mapApiErrorToFrench(updateRatesMutation.error));
    }
  };

  const exportXlsx = async (kind: "bilan" | "resultat" | "tva" | "balance" | "tresorerie") => {
    setExportError(null);
    setExportDone(null);
    try {
      const filename = await exportMutation.mutateAsync({
        kind,
        year,
        month:
          kind === "bilan" || kind === "balance" || kind === "tresorerie" ? bilanMonth : undefined,
      });
      setExportDone(t("accounting.exportDone").replace("{filename}", filename));
    } catch {
      setExportError(mapApiErrorToFrench(exportMutation.error));
    }
  };

  const pdfMutation = useExportAccountingPdf();

  const exportPdf = async (kind: "bilan" | "resultat" | "tva" | "tresorerie") => {
    setExportError(null);
    setExportDone(null);
    try {
      const filename = await pdfMutation.mutateAsync({
        kind,
        year,
        month: kind === "bilan" || kind === "tresorerie" ? bilanMonth : undefined,
      });
      setExportDone(t("accounting.exportDone").replace("{filename}", filename));
    } catch {
      setExportError(mapApiErrorToFrench(pdfMutation.error));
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
            {t("accounting.cashFlowSection")}
          </Text>
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                {t("accounting.cashFlowOpening")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(cashFlowQuery.data?.openingBalance ?? "0.000")}
              </Text>
            </View>
            {(cashFlowQuery.data?.months ?? []).map((line) => (
              <View key={line.month} style={styles.resultRow}>
                <Text style={[styles.cardLabel, { color: colors.textMuted }]}>
                  {line.monthTitle}
                </Text>
                <Text
                  style={[
                    styles.cardValue,
                    { color: Number(line.net) < 0 ? colors.danger : colors.text },
                  ]}
                >
                  {formatTnd(line.net)}
                </Text>
              </View>
            ))}
            <View style={styles.resultRow}>
              <Text style={[styles.cardLabelBold, { color: colors.text }]}>
                {t("accounting.cashFlowClosing")}
              </Text>
              <Text style={[styles.cardValue, { color: colors.text }]}>
                {formatTnd(cashFlowQuery.data?.closingBalance ?? "0.000")}
              </Text>
            </View>
          </View>
          {cashFlowQuery.data ? (
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <Text style={[styles.cardLabelBold, { color: colors.text }]}>
                {t("accounting.cashFlowForecast").replace(
                  "{month}",
                  cashFlowQuery.data.forecast.monthTitle,
                )}
              </Text>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {t("accounting.cashFlowForecastValue")
                  .replace("{net}", formatTnd(cashFlowQuery.data.forecast.netFlow))
                  .replace("{closing}", formatTnd(cashFlowQuery.data.forecast.expectedClosing))}
              </Text>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {t("accounting.cashFlowMethod")}
              </Text>
            </View>
          ) : null}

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

          <Button
            title={t("accounting.exportCashFlow")}
            onPress={() => void exportXlsx("tresorerie")}
            loading={exportMutation.isPending && exportMutation.variables?.kind === "tresorerie"}
            variant="secondary"
          />

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.exportPdf")}
          </Text>
          <Button
            title={t("accounting.exportBalancePdf")}
            onPress={() => void exportPdf("bilan")}
            loading={pdfMutation.isPending && pdfMutation.variables?.kind === "bilan"}
          />
          <Button
            title={t("accounting.exportIncomePdf")}
            onPress={() => void exportPdf("resultat")}
            loading={pdfMutation.isPending && pdfMutation.variables?.kind === "resultat"}
            variant="secondary"
          />
          <Button
            title={t("accounting.exportCashFlowPdf")}
            onPress={() => void exportPdf("tresorerie")}
            loading={pdfMutation.isPending && pdfMutation.variables?.kind === "tresorerie"}
            variant="secondary"
          />
          <Button
            title={t("accounting.exportVatPdf")}
            onPress={() => void exportPdf("tva")}
            loading={pdfMutation.isPending && pdfMutation.variables?.kind === "tva"}
            variant="secondary"
          />

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("accounting.vatRatesSection")}
          </Text>
          <View style={[styles.card, { backgroundColor: colors.surface }]}>
            <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
              {t("accounting.vatRatesHint")}
            </Text>
            <View style={styles.chipRow}>
              {draftRates.map((rate) => (
                <Pressable
                  key={rate}
                  onPress={() => removeRate(rate)}
                  accessibilityRole="button"
                  accessibilityLabel={t("accounting.vatRatesRemove").replace(
                    "{rate}",
                    String(rate),
                  )}
                  style={[
                    styles.chip,
                    {
                      backgroundColor: colors.surface,
                      borderColor: colors.border,
                    },
                  ]}
                >
                  <Text style={{ color: colors.text, fontSize: 12 }}>{rate} %</Text>
                </Pressable>
              ))}
            </View>
            <TextField
              label={t("accounting.vatRatesAddLabel")}
              value={newRate}
              onChangeText={setNewRate}
              keyboardType="number-pad"
            />
            <View style={styles.ratesActions}>
              <Button title={t("accounting.vatRatesAdd")} onPress={addRate} variant="secondary" />
              <Button
                title={t("accounting.vatRatesSave")}
                onPress={() => void saveRates()}
                loading={updateRatesMutation.isPending}
              />
            </View>
            <ErrorBanner message={ratesError} />
            {ratesDone !== null ? (
              <Text style={[styles.success, { color: colors.success }]}>{ratesDone}</Text>
            ) : null}
          </View>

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
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  ratesActions: { flexDirection: "row", gap: 8 },
});
