/**
 * Expense report screen (French UI): month navigator, totals per category
 * with share bars, and a PDF export saved to the app cache directory.
 */
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { useExpenseReport, useExportReportPdf } from "../../hooks/useReports";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import {
  currentMonthKey,
  monthTitleFr,
  monthsAheadKey,
  monthsAgoKey,
  shiftMonthKey,
} from "../../utils/dates";
import { formatTnd } from "../../utils/money";
import { useTheme } from "../../theme/ThemeProvider";

/** Mirror of the backend month window (24 months back, 12 ahead). */
const EARLIEST_MONTH = monthsAgoKey(24);
const LATEST_MONTH = monthsAheadKey(12);

export function ReportsScreen() {
  const { colors } = useTheme();
  const [month, setMonth] = useState(currentMonthKey());
  const query = useExpenseReport(month);
  const report = query.data;

  const exportMutation = useExportReportPdf();
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportDone, setExportDone] = useState<string | null>(null);

  const exportPdf = async () => {
    setExportError(null);
    setExportDone(null);
    try {
      const filename = await exportMutation.mutateAsync(month);
      setExportDone(t("reports.exportDone").replace("{filename}", filename));
    } catch {
      setExportError(mapApiErrorToFrench(exportMutation.error));
    }
  };

  const sharePercent = (share: number) =>
    `${String(Math.round(share * 1000) / 10).replace(".", ",")} %`;

  return (
    <Screen scroll style={styles.screen}>
      <View style={styles.monthRow}>
        <Pressable
          onPress={() => setMonth((current) => shiftMonthKey(current, -1))}
          accessibilityRole="button"
          accessibilityLabel={t("reports.previousMonth")}
          disabled={month <= EARLIEST_MONTH}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>‹</Text>
        </Pressable>
        <Text style={[styles.monthTitle, { color: colors.text }]}>{monthTitleFr(month)}</Text>
        <Pressable
          onPress={() => setMonth((current) => shiftMonthKey(current, 1))}
          accessibilityRole="button"
          accessibilityLabel={t("reports.nextMonth")}
          disabled={month >= LATEST_MONTH}
          style={[styles.arrow, { borderColor: colors.border }]}
        >
          <Text style={[styles.arrowText, { color: colors.text }]}>›</Text>
        </Pressable>
      </View>

      {query.isPending ? (
        <View style={styles.center}>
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
      ) : report === undefined ? null : (
        <>
          <View style={[styles.totalCard, { backgroundColor: colors.surface }]}>
            <Text style={[styles.totalLabel, { color: colors.textMuted }]}>
              {t("reports.totalTitle")}
            </Text>
            <Text style={[styles.totalAmount, { color: colors.danger }]}>
              {formatTnd(report.total)}
            </Text>
            <Text style={[styles.totalMeta, { color: colors.textMuted }]}>
              {t("reports.count").replace("{count}", String(report.count))}
            </Text>
          </View>

          <Text style={[styles.section, { color: colors.primary }]}>
            {t("reports.categoriesSection")}
          </Text>
          {report.categories.length === 0 ? (
            <View style={styles.center}>
              <Text style={[styles.emptyTitle, { color: colors.text }]}>
                {t("reports.emptyTitle")}
              </Text>
              <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
                {t("reports.emptyHint")}
              </Text>
            </View>
          ) : (
            report.categories.map((line) => (
              <View
                key={line.categoryId ?? "none"}
                style={[styles.lineCard, { backgroundColor: colors.surface }]}
              >
                <View style={styles.lineHeader}>
                  <View style={[styles.dot, { backgroundColor: line.color }]} />
                  <Text style={[styles.lineName, { color: colors.text }]} numberOfLines={1}>
                    {line.name}
                  </Text>
                  <Text style={[styles.lineShare, { color: colors.textMuted }]}>
                    {sharePercent(line.share)}
                  </Text>
                </View>
                <View style={[styles.bar, { backgroundColor: colors.border }]}>
                  <View
                    style={[
                      styles.barFill,
                      {
                        backgroundColor: line.color,
                        width: `${Math.min(100, Math.round(line.share * 100))}%`,
                      },
                    ]}
                  />
                </View>
                <Text style={[styles.lineMeta, { color: colors.text }]}>
                  {formatTnd(line.total)} ·{" "}
                  {t("reports.count").replace("{count}", String(line.count))}
                </Text>
              </View>
            ))
          )}

          <Button
            title={t("reports.exportPdf")}
            onPress={() => void exportPdf()}
            loading={exportMutation.isPending}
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
  monthRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 16 },
  arrow: {
    width: 44,
    height: 44,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  arrowText: { fontSize: 24, fontWeight: "700" },
  monthTitle: { fontSize: 18, fontWeight: "700", minWidth: 160, textAlign: "center" },
  center: { alignItems: "center", paddingVertical: 32, gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14 },
  totalCard: { borderRadius: 12, padding: 16, gap: 4, alignItems: "center" },
  totalLabel: { fontSize: 13, fontWeight: "600", textTransform: "uppercase" },
  totalAmount: { fontSize: 26, fontWeight: "700" },
  totalMeta: { fontSize: 13 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  lineCard: { borderRadius: 12, padding: 14, gap: 8 },
  lineHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  lineName: { flex: 1, fontSize: 15, fontWeight: "600" },
  lineShare: { fontSize: 13, fontWeight: "700" },
  bar: { height: 6, borderRadius: 3, overflow: "hidden" },
  barFill: { height: 6, borderRadius: 3 },
  lineMeta: { fontSize: 13 },
  success: { fontSize: 13, fontWeight: "600" },
});
