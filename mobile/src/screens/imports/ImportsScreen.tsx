/**
 * Imports screen (French UI): CSV text import form, history list with
 * per-import rollback. Row errors of failed imports are displayed inline.
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Switch, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import {
  useAnalyzeCsvText,
  useImportCsvText,
  useImports,
  useRollbackImport,
} from "../../hooks/useImports";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t, type FrKey } from "../../i18n/fr";
import { formatDateFr } from "../../utils/dates";
import { useTheme } from "../../theme/ThemeProvider";
import type { ImportAnalysis, ImportItem } from "../../api/types";

const SOURCE_LABEL: Record<ImportItem["source"], FrKey> = {
  csv: "imports.source.csv",
  excel: "imports.source.excel",
  bank_sandbox: "imports.source.bank_sandbox",
};

const STATUS_LABEL: Record<ImportItem["status"], FrKey> = {
  completed: "imports.status.completed",
  failed: "imports.status.failed",
  rolled_back: "imports.status.rolled_back",
};

export function ImportsScreen() {
  const { colors } = useTheme();
  const query = useImports();
  const imports: ImportItem[] = query.data?.items ?? [];

  const [filename, setFilename] = useState("");
  const [content, setContent] = useState("");
  const [skipDuplicates, setSkipDuplicates] = useState(true);
  const [importError, setImportError] = useState<string | null>(null);
  const [importDone, setImportDone] = useState<string | null>(null);
  const importMutation = useImportCsvText();
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<ImportAnalysis | null>(null);
  const analyzeMutation = useAnalyzeCsvText();

  const [rollbackError, setRollbackError] = useState<string | null>(null);
  const [rollbackDone, setRollbackDone] = useState<string | null>(null);
  const rollbackMutation = useRollbackImport();

  const submit = async () => {
    setImportError(null);
    setImportDone(null);
    if (filename.trim() === "") {
      setImportError(t("imports.validation.filenameRequired"));
      return;
    }
    if (content.trim() === "") {
      setImportError(t("imports.validation.contentRequired"));
      return;
    }
    setAnalysis(null);
    setAnalysisError(null);
    try {
      const result = await importMutation.mutateAsync({
        filename: filename.trim(),
        content,
        skipDuplicates,
      });
      let done = t("imports.imported").replace("{imported}", String(result.counts.imported));
      if (result.counts.duplicates > 0) {
        const key = skipDuplicates ? "imports.duplicatesSkipped" : "imports.duplicatesImported";
        done += " " + t(key).replace("{count}", String(result.counts.duplicates));
      }
      setImportDone(done);
      setContent("");
    } catch {
      setImportError(mapApiErrorToFrench(importMutation.error));
    }
  };

  const analyze = async () => {
    setAnalysisError(null);
    setAnalysis(null);
    setImportError(null);
    if (filename.trim() === "") {
      setAnalysisError(t("imports.validation.filenameRequired"));
      return;
    }
    if (content.trim() === "") {
      setAnalysisError(t("imports.validation.contentRequired"));
      return;
    }
    try {
      const result = await analyzeMutation.mutateAsync({
        filename: filename.trim(),
        content,
      });
      setAnalysis(result);
    } catch {
      setAnalysisError(mapApiErrorToFrench(analyzeMutation.error));
    }
  };

  const rollback = async (id: string) => {
    setRollbackError(null);
    setRollbackDone(null);
    try {
      await rollbackMutation.mutateAsync(id);
      setRollbackDone(t("imports.rollbackDone"));
    } catch {
      setRollbackError(mapApiErrorToFrench(rollbackMutation.error));
    }
  };

  const statusColor = (status: ImportItem["status"]) =>
    status === "failed"
      ? colors.danger
      : status === "rolled_back"
        ? colors.textMuted
        : colors.success;

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("imports.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("imports.subtitle")}</Text>

      <Text style={[styles.section, { color: colors.primary }]}>{t("imports.pasteSection")}</Text>
      <TextField
        label={t("imports.filenameLabel")}
        value={filename}
        onChangeText={(value) => {
          setFilename(value);
          setImportDone(null);
        }}
        autoCapitalize="none"
      />
      <TextField
        label={t("imports.contentLabel")}
        value={content}
        onChangeText={(value) => {
          setContent(value);
          setImportDone(null);
        }}
        multiline
        accessibilityHint={t("imports.pasteHint")}
      />
      <View style={[styles.switchRow, { borderColor: colors.border }]}>
        <View style={styles.switchText}>
          <Text style={{ color: colors.text, fontSize: 14 }}>
            {t("imports.skipDuplicatesLabel")}
          </Text>
          <Text style={[styles.hint, { color: colors.textMuted }]}>
            {t("imports.skipDuplicatesHint")}
          </Text>
        </View>
        <Switch
          value={skipDuplicates}
          onValueChange={(value) => {
            setSkipDuplicates(value);
            setImportDone(null);
          }}
          trackColor={{ true: colors.primary, false: colors.border }}
          accessibilityLabel={t("imports.skipDuplicatesLabel")}
        />
      </View>
      <View style={styles.formActions}>
        <Button
          title={t("imports.submit")}
          onPress={() => void submit()}
          loading={importMutation.isPending}
        />
        <Button
          title={t("imports.analyze")}
          onPress={() => void analyze()}
          loading={analyzeMutation.isPending}
          variant="secondary"
        />
      </View>
      <ErrorBanner message={importError} />
      {importDone ? (
        <Text style={[styles.success, { color: colors.success }]}>{importDone}</Text>
      ) : null}
      <ErrorBanner message={analysisError} />
      {analysis ? (
        <View style={[styles.analysisCard, { backgroundColor: colors.surface }]}>
          <Text style={[styles.analysisTitle, { color: colors.text }]}>
            {t("imports.analysisSummary")
              .replace("{rows}", String(analysis.rows))
              .replace("{valid}", String(analysis.valid))
              .replace("{duplicates}", String(analysis.duplicates.length))
              .replace("{fresh}", String(analysis.fresh))}
          </Text>
          {analysis.invalid.length > 0 ? (
            <Text style={{ color: colors.danger, fontSize: 12 }}>
              {t("imports.analysisInvalidTitle")}
            </Text>
          ) : null}
          {analysis.invalid.slice(0, 3).map((error) => (
            <Text
              key={`inv-${error.row}-${error.field}`}
              style={{ color: colors.danger, fontSize: 12 }}
            >
              {`L${error.row} · ${error.field ?? ""} — ${error.message}`}
            </Text>
          ))}
          {analysis.duplicates.slice(0, 3).map((finding) => (
            <Text
              key={`dup-${finding.row}-${finding.reason}`}
              style={{ color: colors.textMuted, fontSize: 12 }}
            >
              {t(
                finding.reason === "in_file"
                  ? "imports.duplicateInFile"
                  : "imports.duplicateExisting",
              )
                .replace("{row}", String(finding.row))
                .replace("{amount}", finding.amount)}
            </Text>
          ))}
        </View>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>{t("imports.historySection")}</Text>
      {rollbackDone ? (
        <Text style={[styles.success, { color: colors.success }]}>{rollbackDone}</Text>
      ) : null}
      <ErrorBanner message={rollbackError} />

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
      ) : imports.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>{t("imports.emptyTitle")}</Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("imports.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={imports}
          keyExtractor={(item) => item.id}
          scrollEnabled={false}
          renderItem={({ item }) => (
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <View style={styles.cardHeader}>
                <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
                  {t(SOURCE_LABEL[item.source])} · {item.filename}
                </Text>
                <Text style={[styles.badge, { color: statusColor(item.status) }]}>
                  {t(STATUS_LABEL[item.status])}
                </Text>
              </View>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {t("imports.counts")
                  .replace("{rows}", String(item.counts.rows))
                  .replace("{imported}", String(item.counts.imported))
                  .replace("{skipped}", String(item.counts.skipped))}
                {item.counts.duplicates > 0
                  ? " · " +
                    t("imports.countsDuplicates").replace(
                      "{duplicates}",
                      String(item.counts.duplicates),
                    )
                  : ""}
                {" · "}
                {formatDateFr(item.createdAt)}
                {item.account ? ` · ${item.account.name}` : ""}
              </Text>
              {item.rowErrors.length > 0 ? (
                <View style={styles.errorList}>
                  <Text style={[styles.errorTitle, { color: colors.danger }]}>
                    {t("imports.rowErrorsTitle")}
                  </Text>
                  {item.rowErrors.slice(0, 3).map((error) => (
                    <Text
                      key={`${error.row}-${error.field}`}
                      style={{ color: colors.danger, fontSize: 12 }}
                    >
                      {`L${error.row} · ${error.field ?? ""} — ${error.message}`}
                    </Text>
                  ))}
                </View>
              ) : null}
              {item.status === "completed" ? (
                <Button
                  title={t("imports.rollback")}
                  onPress={() => void rollback(item.id)}
                  loading={rollbackMutation.isPending && rollbackMutation.variables === item.id}
                  variant="danger"
                />
              ) : null}
            </View>
          )}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  center: { alignItems: "center", paddingVertical: 32, gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14 },
  success: { fontSize: 13, fontWeight: "600" },
  card: { borderRadius: 12, padding: 14, gap: 8 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { fontSize: 13, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
  errorList: { gap: 2 },
  errorTitle: { fontSize: 13, fontWeight: "700" },
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
  },
  switchText: { flex: 1, gap: 2 },
  hint: { fontSize: 12 },
  formActions: { flexDirection: "row", gap: 8, marginTop: 4 },
  analysisCard: { borderRadius: 12, padding: 14, gap: 4 },
  analysisTitle: { fontSize: 13, fontWeight: "600" },
});
