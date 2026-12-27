/**
 * Expense report form (create + edit) — notes de frais, French UI (Phase 7).
 *
 * A title, an optional "YYYY-MM" period (month stepper with a none toggle)
 * and a transaction picker over the user's EXPENSES (paginated, "Charger
 * plus"): only expenses can join a note de frais, and the server enforces
 * that one expense belongs to at most one non-rejected note. The total is
 * shown as a live preview but always computed again by the server.
 *
 * Editing a rejected report reopens it as a draft (the only exit from
 * "rejected"); submitted/approved reports are never editable.
 */
import { useMemo, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import type { Transaction } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import {
  useCreateExpenseReport,
  useDeleteExpenseReport,
  useExpenseReport,
  useUpdateExpenseReport,
} from "../../hooks/useExpenseReports";
import { useTransactionsInfinite } from "../../hooks/useTransactions";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { ExpenseReportFormScreenProps } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { currentMonthKey, formatDateFr, monthTitleFr, shiftMonthKey } from "../../utils/dates";
import { formatTnd } from "../../utils/money";

export function ExpenseReportFormScreen({ navigation, route }: ExpenseReportFormScreenProps) {
  const reportId = route.params?.reportId;
  const editing = reportId !== undefined;
  const { colors } = useTheme();

  const existingQuery = useExpenseReport(editing ? reportId : undefined);
  const expensesQuery = useTransactionsInfinite({ type: "expense", pageSize: 20 });
  const createMutation = useCreateExpenseReport();
  const updateMutation = useUpdateExpenseReport();
  const deleteMutation = useDeleteExpenseReport();

  // Wait for the report so the pre-selected transactions are stable.
  if (editing && (existingQuery.isPending || existingQuery.data === undefined)) {
    return (
      <Screen>
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
        </View>
      </Screen>
    );
  }

  const existing = existingQuery.data;
  const expenses: Transaction[] = expensesQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <ExpenseReportForm
      key={reportId ?? "create"}
      editing={editing}
      reportId={reportId}
      rejected={existing?.status === "rejected"}
      defaultTitle={existing?.title ?? ""}
      defaultPeriod={existing?.period ?? null}
      /** Lines of a rejected report may reference deleted transactions
       * (claims were released); those ids must not be pre-selected. */
      defaultSelected={
        existing?.transactions?.filter((line) => !line.missing).map((line) => line.id) ?? []
      }
      expenses={expenses}
      hasMoreExpenses={expensesQuery.hasNextPage === true}
      loadingMore={expensesQuery.isFetchingNextPage}
      onLoadMore={() => void expensesQuery.fetchNextPage()}
      submitting={createMutation.isPending || updateMutation.isPending || deleteMutation.isPending}
      onSubmit={(values) => {
        if (editing) {
          return updateMutation.mutateAsync({ id: reportId as string, changes: values });
        }
        return createMutation.mutateAsync(values);
      }}
      onDelete={
        editing && existing?.status === "draft"
          ? () =>
              deleteMutation.mutateAsync(reportId as string).then(() => {
                navigation.goBack();
              })
          : undefined
      }
      serverError={
        createMutation.isError || updateMutation.isError || deleteMutation.isError
          ? mapApiErrorToFrench(
              createMutation.error ?? updateMutation.error ?? deleteMutation.error,
            )
          : null
      }
      onDone={() => navigation.goBack()}
    />
  );
}

interface FormProps {
  editing: boolean;
  reportId?: string;
  rejected: boolean;
  defaultTitle: string;
  defaultPeriod: string | null;
  defaultSelected: string[];
  expenses: Transaction[];
  hasMoreExpenses: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
  submitting: boolean;
  onSubmit: (values: {
    title: string;
    period: string | null;
    transactionIds: string[];
  }) => Promise<unknown>;
  onDelete?: () => Promise<unknown>;
  serverError: string | null;
  onDone: () => void;
}

function ExpenseReportForm(props: FormProps) {
  const { colors } = useTheme();
  const [title, setTitle] = useState(props.defaultTitle);
  const [periodEnabled, setPeriodEnabled] = useState(props.defaultPeriod !== null);
  const [period, setPeriod] = useState(props.defaultPeriod ?? currentMonthKey());
  const [selected, setSelected] = useState<string[]>(props.defaultSelected);
  const [deleteArmed, setDeleteArmed] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const toggle = (id: string) => {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  };

  /** Live preview of the server-computed total (exact TND strings). */
  const selectionTotal = useMemo(() => {
    let sum = 0;
    for (const expense of props.expenses) {
      if (selected.includes(expense.id)) {
        sum += Number(expense.amount);
      }
    }
    return sum.toFixed(3);
  }, [props.expenses, selected]);

  const submit = async () => {
    setLocalError(null);
    if (title.trim().length === 0) {
      setLocalError(t("expenseReportForm.titleRequired"));
      return;
    }
    if (selected.length === 0) {
      setLocalError(t("expenseReportForm.atLeastOne"));
      return;
    }
    try {
      await props.onSubmit({
        title: title.trim(),
        period: periodEnabled ? period : null,
        transactionIds: selected,
      });
      props.onDone();
    } catch {
      // Server errors surface through the mutation state (serverError banner).
    }
  };

  const handleDelete = async () => {
    if (props.onDelete === undefined) {
      return;
    }
    if (!deleteArmed) {
      setDeleteArmed(true); // first press arms, second press confirms
      return;
    }
    try {
      await props.onDelete();
    } catch {
      // Error banner already reflects the failed mutation.
    }
  };

  return (
    <Screen scroll style={styles.screen}>
      <ErrorBanner message={props.serverError ?? localError} />

      {props.rejected ? (
        <View style={[styles.reopenHint, { borderColor: colors.border }]}>
          <Text style={{ color: colors.textMuted, fontSize: 13 }}>
            {t("expenseReportForm.reopenHint")}
          </Text>
        </View>
      ) : null}

      <TextField label={t("expenseReportForm.titleLabel")} value={title} onChangeText={setTitle} />

      <Text style={[styles.label, { color: colors.text }]}>
        {t("expenseReportForm.periodLabel")}
      </Text>
      <View style={styles.periodRow}>
        <Pressable
          onPress={() => setPeriodEnabled(false)}
          accessibilityRole="button"
          accessibilityLabel={t("expenseReportForm.periodNone")}
          accessibilityState={{ selected: !periodEnabled }}
          style={[
            styles.periodChip,
            {
              backgroundColor: !periodEnabled ? colors.primaryMuted : colors.surface,
              borderColor: !periodEnabled ? colors.primary : colors.border,
            },
          ]}
        >
          <Text style={{ color: colors.text, fontSize: 13 }}>
            {t("expenseReportForm.periodNone")}
          </Text>
        </Pressable>
        <Pressable
          onPress={() => setPeriodEnabled(true)}
          accessibilityRole="button"
          accessibilityLabel={t("expenseReportForm.periodToggle")}
          accessibilityState={{ selected: periodEnabled }}
          style={[
            styles.periodChip,
            {
              backgroundColor: periodEnabled ? colors.primaryMuted : colors.surface,
              borderColor: periodEnabled ? colors.primary : colors.border,
            },
          ]}
        >
          <Text style={{ color: colors.text, fontSize: 13 }}>
            {t("expenseReportForm.periodToggle")}
          </Text>
        </Pressable>
      </View>
      {periodEnabled ? (
        <View style={styles.monthRow}>
          <Pressable
            onPress={() => setPeriod((current) => shiftMonthKey(current, -1))}
            accessibilityRole="button"
            accessibilityLabel={t("reports.previousMonth")}
            style={[styles.arrow, { borderColor: colors.border }]}
          >
            <Text style={[styles.arrowText, { color: colors.text }]}>‹</Text>
          </Pressable>
          <Text style={[styles.monthTitle, { color: colors.text }]}>{monthTitleFr(period)}</Text>
          <Pressable
            onPress={() => setPeriod((current) => shiftMonthKey(current, 1))}
            accessibilityRole="button"
            accessibilityLabel={t("reports.nextMonth")}
            style={[styles.arrow, { borderColor: colors.border }]}
          >
            <Text style={[styles.arrowText, { color: colors.text }]}>›</Text>
          </Pressable>
        </View>
      ) : null}

      <Text style={[styles.label, { color: colors.text }]}>
        {t("expenseReportForm.transactionsLabel")}
      </Text>
      <Text style={[styles.hint, { color: colors.textMuted }]}>
        {t("expenseReportForm.transactionsHint")}
      </Text>

      {props.expenses.length === 0 ? (
        <Text style={[styles.empty, { color: colors.textMuted }]}>
          {t("expenseReportForm.noTransactions")}
        </Text>
      ) : (
        <View style={styles.picker}>
          {props.expenses.map((expense) => {
            const active = selected.includes(expense.id);
            return (
              <Pressable
                key={expense.id}
                onPress={() => toggle(expense.id)}
                accessibilityRole="button"
                accessibilityLabel={expense.note ?? expense.category?.name ?? expense.id}
                accessibilityState={{ selected: active }}
                style={[
                  styles.pickerRow,
                  {
                    backgroundColor: active ? colors.primaryMuted : colors.surface,
                    borderColor: active ? colors.primary : colors.border,
                  },
                ]}
              >
                <View
                  style={[
                    styles.dot,
                    { backgroundColor: expense.category?.color ?? colors.border },
                  ]}
                />
                <View style={styles.pickerTexts}>
                  <Text style={[styles.pickerTitle, { color: colors.text }]} numberOfLines={1}>
                    {expense.note ?? expense.category?.name ?? t("transactions.uncategorized")}
                  </Text>
                  <Text style={[styles.pickerMeta, { color: colors.textMuted }]}>
                    {formatDateFr(expense.date)}
                    {expense.category !== null ? ` · ${expense.category.name}` : ""}
                  </Text>
                </View>
                <Text style={[styles.pickerAmount, { color: colors.danger }]}>
                  {formatTnd(expense.amount)}
                </Text>
              </Pressable>
            );
          })}
          {props.hasMoreExpenses ? (
            <Button
              title={props.loadingMore ? t("common.loading") : t("expenseReports.loadMore")}
              onPress={props.onLoadMore}
              variant="secondary"
              disabled={props.loadingMore}
            />
          ) : null}
        </View>
      )}

      <View style={styles.totalRow}>
        <Text style={[styles.totalLabel, { color: colors.textMuted }]}>
          {t("expenseReportForm.selectionTotal")}
        </Text>
        <Text style={[styles.totalAmount, { color: colors.text }]}>
          {formatTnd(selectionTotal)} ·{" "}
          {t("expenseReports.count").replace("{count}", String(selected.length))}
        </Text>
      </View>

      <View style={styles.spacer} />
      <Button
        title={
          props.editing ? t("expenseReportForm.submit.edit") : t("expenseReportForm.submit.create")
        }
        onPress={() => void submit()}
        loading={props.submitting}
      />

      {props.onDelete !== undefined ? (
        <Button
          title={deleteArmed ? t("expenseReportForm.confirmDelete") : t("expenseReportForm.delete")}
          onPress={() => void handleDelete()}
          variant="danger"
          loading={props.submitting}
        />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 8 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  reopenHint: { borderWidth: 1, borderRadius: 12, padding: 12 },
  label: { fontSize: 14, fontWeight: "600", marginTop: 8 },
  hint: { fontSize: 12, marginBottom: 4 },
  periodRow: { flexDirection: "row", gap: 8 },
  periodChip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  monthRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 16 },
  arrow: {
    width: 44,
    height: 44,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  arrowText: { fontSize: 24, lineHeight: 28, fontWeight: "600" },
  monthTitle: { fontSize: 17, fontWeight: "700", minWidth: 150, textAlign: "center" },
  picker: { gap: 8 },
  pickerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    borderRadius: 12,
    borderWidth: 1,
    padding: 12,
  },
  dot: { width: 10, height: 10, borderRadius: 5 },
  pickerTexts: { flex: 1, gap: 2 },
  pickerTitle: { fontSize: 15, fontWeight: "600" },
  pickerMeta: { fontSize: 13 },
  pickerAmount: { fontSize: 15, fontWeight: "700" },
  empty: { fontSize: 14, paddingVertical: 16, textAlign: "center" },
  totalRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: 8,
  },
  totalLabel: { fontSize: 13, fontWeight: "600", textTransform: "uppercase" },
  totalAmount: { fontSize: 16, fontWeight: "700" },
  spacer: { height: 8 },
});
