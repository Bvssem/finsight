/**
 * Expense report detail screen (notes de frais, French UI — Phase 7):
 * the report card with its status badge, the embedded transaction lines,
 * the owner's workflow actions (submit a draft, edit — which reopens a
 * rejected report —, delete a draft) and the PDF download.
 */
import { useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import {
  useDeleteExpenseReport,
  useDownloadExpenseReportPdf,
  useExpenseReport,
  useSubmitExpenseReport,
} from "../../hooks/useExpenseReports";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { ExpenseReportDetailScreenProps } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { formatDateFr, monthTitleFr } from "../../utils/dates";
import { formatTnd } from "../../utils/money";
import { statusLabel } from "./ExpenseReportsScreen";

/** Badge colors per status (theme-independent semantic palette). */
const STATUS_COLORS = {
  draft: "#64748B",
  submitted: "#2563EB",
  approved: "#059669",
  rejected: "#DC2626",
} as const;

function formatDateTimeFr(iso: string): string {
  const date = new Date(iso);
  return `${String(date.getUTCDate()).padStart(2, "0")}/${String(date.getUTCMonth() + 1).padStart(2, "0")}/${date.getUTCFullYear()}`;
}

export function ExpenseReportDetailScreen({ navigation, route }: ExpenseReportDetailScreenProps) {
  const { colors } = useTheme();
  const reportId = route.params.reportId;
  const query = useExpenseReport(reportId);
  const submitMutation = useSubmitExpenseReport();
  const deleteMutation = useDeleteExpenseReport();
  const pdfMutation = useDownloadExpenseReportPdf();

  const [deleteArmed, setDeleteArmed] = useState(false);
  const [pdfDone, setPdfDone] = useState<string | null>(null);

  if (query.isPending) {
    return (
      <Screen>
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
        </View>
      </Screen>
    );
  }
  if (query.isError || query.data === undefined) {
    return (
      <Screen>
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.textMuted }]}>{t("common.error")}</Text>
          <Button
            title={t("common.retry")}
            onPress={() => void query.refetch()}
            variant="secondary"
          />
        </View>
      </Screen>
    );
  }

  const report = query.data;
  const mutationError =
    submitMutation.isError || deleteMutation.isError || pdfMutation.isError
      ? mapApiErrorToFrench(submitMutation.error ?? deleteMutation.error ?? pdfMutation.error)
      : null;

  const submit = async () => {
    try {
      await submitMutation.mutateAsync(reportId);
    } catch {
      // Error banner already reflects the failed mutation.
    }
  };

  const remove = async () => {
    if (!deleteArmed) {
      setDeleteArmed(true); // first press arms, second press confirms
      return;
    }
    try {
      await deleteMutation.mutateAsync(reportId);
      navigation.goBack();
    } catch {
      // Error banner already reflects the failed mutation.
    }
  };

  const downloadPdf = async () => {
    setPdfDone(null);
    try {
      const filename = await pdfMutation.mutateAsync(reportId);
      setPdfDone(t("expenseReportDetail.pdfDone").replace("{filename}", filename));
    } catch {
      // Error banner already reflects the failed mutation.
    }
  };

  return (
    <Screen scroll style={styles.screen}>
      <View style={[styles.card, { backgroundColor: colors.surface }]}>
        <View style={styles.cardHeader}>
          <Text style={[styles.title, { color: colors.text }]}>{report.title}</Text>
          <View style={[styles.badge, { backgroundColor: STATUS_COLORS[report.status] }]}>
            <Text style={styles.badgeText}>{statusLabel(report.status)}</Text>
          </View>
        </View>
        <Text style={[styles.meta, { color: colors.textMuted }]}>
          {report.period !== null ? monthTitleFr(report.period) : t("expenseReports.noPeriod")} ·{" "}
          {t("expenseReports.count").replace("{count}", String(report.transactionCount))}
        </Text>
        <Text style={[styles.total, { color: colors.danger }]}>{formatTnd(report.total)}</Text>
        {report.status === "submitted" ? (
          <Text style={[styles.hint, { color: colors.textMuted }]}>
            {t("expenseReportDetail.waitingHint")}
          </Text>
        ) : null}
        {report.submittedAt !== null ? (
          <Text style={[styles.hint, { color: colors.textMuted }]}>
            {t("expenseReportDetail.submittedAt").replace(
              "{date}",
              formatDateTimeFr(report.submittedAt),
            )}
          </Text>
        ) : null}
        {report.decidedAt !== null ? (
          <Text style={[styles.hint, { color: colors.textMuted }]}>
            {t("expenseReportDetail.decidedAt").replace(
              "{date}",
              formatDateTimeFr(report.decidedAt),
            )}
          </Text>
        ) : null}
        {report.rejectionReason !== null ? (
          <Text style={[styles.reason, { color: colors.danger }]}>
            {t("expenseReportDetail.rejectionReason").replace("{reason}", report.rejectionReason)}
          </Text>
        ) : null}
      </View>

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("expenseReportDetail.transactions")}
      </Text>
      {(report.transactions ?? []).map((line) => (
        <View key={line.id} style={[styles.line, { backgroundColor: colors.surface }]}>
          <View style={[styles.dot, { backgroundColor: line.categoryColor ?? colors.border }]} />
          <View style={styles.lineTexts}>
            {line.missing ? (
              <Text style={[styles.lineTitle, { color: colors.textMuted }]}>
                {t("expenseReportDetail.missingTransaction")}
              </Text>
            ) : (
              <>
                <Text style={[styles.lineTitle, { color: colors.text }]} numberOfLines={1}>
                  {line.note ?? line.category ?? t("transactions.uncategorized")}
                </Text>
                <Text style={[styles.lineMeta, { color: colors.textMuted }]}>
                  {line.date !== null ? formatDateFr(line.date) : "—"}
                  {line.category !== null ? ` · ${line.category}` : ""}
                </Text>
              </>
            )}
          </View>
          <Text style={[styles.lineAmount, { color: colors.danger }]}>
            {line.missing || line.amount === null ? "—" : formatTnd(line.amount)}
          </Text>
        </View>
      ))}

      <ErrorBanner message={mutationError} />
      {pdfDone !== null ? (
        <Text style={[styles.success, { color: colors.success }]}>{pdfDone}</Text>
      ) : null}

      <View style={styles.spacer} />
      {report.status === "draft" ? (
        <>
          <Button
            title={t("expenseReportDetail.submit")}
            onPress={() => void submit()}
            loading={submitMutation.isPending}
          />
          <Button
            title={t("expenseReportDetail.edit")}
            onPress={() => navigation.navigate("ExpenseReportForm", { reportId })}
            variant="secondary"
            disabled={submitMutation.isPending}
          />
          <Button
            title={
              deleteArmed ? t("expenseReportDetail.confirmDelete") : t("expenseReportDetail.delete")
            }
            onPress={() => void remove()}
            variant="danger"
            disabled={deleteMutation.isPending}
          />
          <Button
            title={t("expenseReportDetail.downloadPdf")}
            onPress={() => void downloadPdf()}
            variant="secondary"
            loading={pdfMutation.isPending}
          />
        </>
      ) : (
        <>
          {report.status === "rejected" ? (
            <Button
              title={t("expenseReportDetail.edit")}
              onPress={() => navigation.navigate("ExpenseReportForm", { reportId })}
              variant="secondary"
            />
          ) : null}
          <Button
            title={t("expenseReportDetail.downloadPdf")}
            onPress={() => void downloadPdf()}
            variant="secondary"
            loading={pdfMutation.isPending}
          />
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  card: { borderRadius: 12, padding: 16, gap: 6 },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  title: { flex: 1, fontSize: 18, fontWeight: "700" },
  badge: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  badgeText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700" },
  meta: { fontSize: 13 },
  total: { fontSize: 24, fontWeight: "700" },
  hint: { fontSize: 13 },
  reason: { fontSize: 13, fontWeight: "600" },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 8 },
  line: {
    borderRadius: 12,
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  dot: { width: 10, height: 10, borderRadius: 5 },
  lineTexts: { flex: 1, gap: 2 },
  lineTitle: { fontSize: 15, fontWeight: "600" },
  lineMeta: { fontSize: 13 },
  lineAmount: { fontSize: 15, fontWeight: "700" },
  success: { fontSize: 13, fontWeight: "600" },
  spacer: { height: 8 },
});
