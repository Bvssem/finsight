/**
 * ML insights screen (Phase 4): anomaly flags, budget recommendations and
 * the audited auto-labeling of uncategorized transactions.
 *
 * Everything shown here is computed from the user's OWN history: the
 * anomalies are robust-statistics outliers (median/MAD), the
 * recommendations are deterministic rules, and the auto-labeling only
 * applies the user's per-user Naive Bayes model above a confidence bar.
 */
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import {
  useAnomalies,
  useAutoLabel,
  useAutoLabelPreview,
  useRecommendations,
} from "../../hooks/useInsights";
import { t } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";
import type { MlRecommendation } from "../../api/types";
import { formatTnd } from "../../utils/money";

export function InsightsScreen() {
  const { colors } = useTheme();
  const anomaliesQuery = useAnomalies();
  const recommendationsQuery = useRecommendations();
  const previewQuery = useAutoLabelPreview();
  const autoLabel = useAutoLabel();

  const anomalies = anomaliesQuery.anomalies;
  const recommendations = recommendationsQuery.recommendations;
  const result = autoLabel.data ?? null;

  return (
    <Screen>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={[styles.title, { color: colors.text }]}>{t("insights.title")}</Text>
        <Text style={[styles.subtitle, { color: colors.textMuted }]}>
          {t("insights.subtitle")}
        </Text>

        {/* ------------------------------------------------------ anomalies */}
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>
            {t("insights.anomalies.title")}
          </Text>
          {anomaliesQuery.isError ? (
            <ErrorBanner message={t("common.error")} />
          ) : anomaliesQuery.isPending ? (
            <ActivityIndicator color={colors.primary} />
          ) : anomalies.length === 0 ? (
            <Text style={[styles.empty, { color: colors.textMuted }]}>
              {t("insights.anomalies.empty")}
            </Text>
          ) : (
            <>
              <Text style={[styles.meta, { color: colors.textMuted }]}>
                {`${String(anomaliesQuery.scanned)} ${t("insights.anomalies.scanned")}`}
              </Text>
              {anomalies.map((anomaly) => (
                <View
                  key={anomaly.transactionId}
                  style={[styles.item, { borderColor: colors.border }]}
                >
                  <Text style={[styles.itemTitle, { color: colors.text }]}>
                    {anomaly.categoryName ?? t("transactions.uncategorized")}
                  </Text>
                  {anomaly.note ? (
                    <Text style={[styles.itemNote, { color: colors.textMuted }]}>
                      {anomaly.note}
                    </Text>
                  ) : null}
                  <Text style={[styles.itemAmount, { color: colors.primary }]}>
                    {formatTnd(anomaly.amount)}
                  </Text>
                  <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
                    {`${t("insights.anomalies.median")} ${formatTnd(anomaly.median)} · z = ${anomaly.zScore.toLocaleString("fr-FR")}`}
                  </Text>
                  <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
                    {`${t("insights.anomalies.severityLabel")} : ${
                      anomaly.severity === "high"
                        ? t("insights.anomalies.severity.high")
                        : t("insights.anomalies.severity.medium")
                    }`}
                  </Text>
                </View>
              ))}
            </>
          )}
        </View>

        {/* ---------------------------------------------- recommendations */}
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>
            {t("insights.recommendations.title")}
          </Text>
          {recommendationsQuery.isError ? (
            <ErrorBanner message={t("common.error")} />
          ) : recommendationsQuery.isPending ? (
            <ActivityIndicator color={colors.primary} />
          ) : recommendations.length === 0 ? (
            <Text style={[styles.empty, { color: colors.textMuted }]}>
              {t("insights.recommendations.empty")}
            </Text>
          ) : (
            recommendations.map((item, index) => (
              <RecommendationRow key={`${item.kind}-${index}`} item={item} />
            ))
          )}
        </View>

        {/* ---------------------------------------------------- auto-label */}
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>
            {t("insights.autoLabel.title")}
          </Text>
          {previewQuery.isError ? (
            <ErrorBanner message={t("common.error")} />
          ) : previewQuery.isPending ? (
            <ActivityIndicator color={colors.primary} />
          ) : previewQuery.data === null || !previewQuery.data.trained ? (
            <Text style={[styles.empty, { color: colors.textMuted }]}>
              {t("insights.autoLabel.notTrained")}
            </Text>
          ) : (
            <>
              {previewQuery.data.candidates > 0 ? (
                <Text style={[styles.meta, { color: colors.textMuted }]}>
                  {`${String(previewQuery.data.candidates)} ${t("insights.autoLabel.canLabel")}`}
                </Text>
              ) : result ? null : (
                <Text style={[styles.empty, { color: colors.textMuted }]}>
                  {t("insights.autoLabel.nothing")}
                </Text>
              )}
              {previewQuery.data.candidates > 0 ? (
                <Button
                  title={
                    autoLabel.isPending
                      ? t("insights.autoLabel.running")
                      : t("insights.autoLabel.run")
                  }
                  onPress={() => autoLabel.mutate()}
                  disabled={autoLabel.isPending}
                />
              ) : null}
              {autoLabel.isError ? (
                <ErrorBanner message={t("insights.autoLabel.error")} />
              ) : null}
              {result ? (
                <View style={styles.result}>
                  <Text style={[styles.itemTitle, { color: colors.text }]}>
                    {`${String(result.labeled)} ${t("insights.autoLabel.labeled")}`}
                  </Text>
                  <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
                    {`${String(result.skipped)} ${t("insights.autoLabel.skipped")}`}
                  </Text>
                  {result.averageConfidence !== null ? (
                    <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
                      {`${t("insights.autoLabel.avgConfidence")} : ${Math.round(result.averageConfidence * 100)} %`}
                    </Text>
                  ) : null}
                </View>
              ) : null}
            </>
          )}
        </View>
      </ScrollView>
    </Screen>
  );
}

/** One recommendation row: kind label + the amounts relevant to that kind. */
function RecommendationRow({ item }: { item: MlRecommendation }) {
  const { colors } = useTheme();

  const kindLabel = t(`insights.rec.${item.kind}` as Parameters<typeof t>[0]);
  const title = item.note ?? item.categoryName ?? kindLabel;

  return (
    <View style={[styles.item, { borderColor: colors.border }]}>
      <Text style={[styles.itemTitle, { color: colors.text }]}>{title}</Text>
      <Text style={[styles.itemKind, { color: colors.primary }]}>{kindLabel}</Text>
      {item.kind === "budget_overrun_risk" ? (
        <>
          <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
            {`${t("insights.rec.detail.spent")} ${formatTnd(item.spent ?? "0.000")} · ${t("insights.rec.detail.budget")} ${formatTnd(item.budget ?? "0.000")}`}
          </Text>
          <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
            {`${t("insights.rec.detail.projection")} : ${formatTnd(item.projection ?? "0.000")}`}
          </Text>
        </>
      ) : null}
      {item.kind === "recurring_expense" ? (
        <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
          {`≈ ${formatTnd(item.amount ?? "0.000")} ${t("insights.rec.detail.perMonth")} · ${String(item.occurrences ?? 0)} ${t("insights.rec.detail.occurrences")}`}
        </Text>
      ) : null}
      {item.kind === "budget_suggestion" ? (
        <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
          {`${t("insights.rec.detail.suggested")} : ${formatTnd(item.amount ?? "0.000")} ${t("insights.rec.detail.perMonth")} · ${String(item.monthsPresent ?? 0)} ${t("insights.rec.detail.monthsPresent")}`}
        </Text>
      ) : null}
      {item.kind === "savings_hint" ? (
        <Text style={[styles.itemDetail, { color: colors.textMuted }]}>
          {`≈ ${formatTnd(item.amount ?? "0.000")} ${t("insights.rec.detail.perMonth")} ${t("insights.rec.detail.freed")} · ${t("insights.rec.detail.monthlyTotal")} : ${formatTnd(item.monthlyTotal ?? "0.000")}`}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: 24 },
  title: { fontSize: 22, fontWeight: "700" },
  subtitle: { fontSize: 13 },
  card: { borderRadius: 12, padding: 14, gap: 10 },
  cardTitle: { fontSize: 16, fontWeight: "700" },
  meta: { fontSize: 12 },
  empty: { fontSize: 13 },
  item: { borderTopWidth: 1, paddingTop: 10, gap: 2 },
  itemTitle: { fontSize: 15, fontWeight: "600" },
  itemKind: { fontSize: 12, fontWeight: "600" },
  itemNote: { fontSize: 12 },
  itemAmount: { fontSize: 16, fontWeight: "700" },
  itemDetail: { fontSize: 12 },
  result: { gap: 2 },
});
