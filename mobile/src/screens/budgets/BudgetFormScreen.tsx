/**
 * Budget entry form (create + edit) — French UI, React Hook Form + zod.
 * Creation picks a category (or "Toutes les dépenses"), a month via ‹ ›
 * stepper, a TND limit (French decimal comma, 3 decimals) and an optional
 * alert threshold. In edit mode the category and month are read-only; the
 * limit and threshold stay editable, plus a two-press delete.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { z } from "zod";
import type { Budget } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { useCategories } from "../../hooks/useCategories";
import {
  useBudget,
  useCreateBudget,
  useDeleteBudget,
  useUpdateBudget,
} from "../../hooks/useBudgets";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { BudgetFormScreenProps } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import {
  currentMonthKey,
  monthTitleFr,
  monthsAheadKey,
  monthsAgoKey,
  shiftMonthKey,
} from "../../utils/dates";
import { MAX_AMOUNT, parseAmountInput, toApiAmount } from "../../utils/money";

/** Mirror of the backend month window (24 months back, 12 ahead). */
const EARLIEST_MONTH = monthsAgoKey(24);
const LATEST_MONTH = monthsAheadKey(12);

function isThreshold(value: string): boolean {
  if (!/^\d{1,3}$/.test(value)) {
    return false;
  }
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed >= 1 && parsed <= 100;
}

const budgetSchema = z.object({
  categoryId: z.string(), // "" = budget over all expenses
  month: z.string(),
  limit: z
    .string()
    .min(1, { error: t("budgetForm.validation.limitRequired") })
    .refine((value) => parseAmountInput(value) !== null, {
      error: t("budgetForm.validation.limitInvalid"),
    })
    .refine((value) => (parseAmountInput(value) ?? 0) <= MAX_AMOUNT, {
      error: t("budgetForm.validation.limitTooLarge"),
    }),
  threshold: z.string().refine((value) => value === "" || isThreshold(value), {
    error: t("budgetForm.validation.thresholdInvalid"),
  }),
});

type BudgetFormValues = z.infer<typeof budgetSchema>;

export function BudgetFormScreen({ navigation, route }: BudgetFormScreenProps) {
  const budgetId = route.params?.budgetId;
  const editing = budgetId !== undefined;
  const { colors } = useTheme();

  const categoriesQuery = useCategories("expense");
  const existingQuery = useBudget(editing ? budgetId : undefined);
  const createMutation = useCreateBudget();
  const updateMutation = useUpdateBudget();
  const deleteMutation = useDeleteBudget();

  // In edit mode, wait for the budget so default values are stable.
  if (editing && (existingQuery.isPending || existingQuery.data === undefined)) {
    return (
      <Screen>
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
          <Text style={{ color: colors.textMuted }}>{t("budgetForm.loadingBudget")}</Text>
        </View>
      </Screen>
    );
  }

  const existing = existingQuery.data;

  return (
    <BudgetForm
      key={budgetId ?? `create-${route.params?.month ?? currentMonthKey()}`}
      editing={editing}
      budgetId={budgetId}
      existing={existing}
      defaultValues={{
        categoryId: existing?.category?.id ?? "",
        month: existing?.month ?? route.params?.month ?? currentMonthKey(),
        limit: existing ? existing.amountLimit.replace(".", ",") : "",
        threshold: existing ? String(existing.alertThreshold) : "",
      }}
      categories={categoriesQuery.data ?? []}
      submitting={createMutation.isPending || updateMutation.isPending || deleteMutation.isPending}
      onSubmit={(values) => {
        const amountLimit = toApiAmount(parseAmountInput(values.limit) as number);
        if (editing) {
          const changes: { amountLimit?: string; alertThreshold?: number } = { amountLimit };
          if (values.threshold !== "") {
            changes.alertThreshold = Number(values.threshold);
          }
          return updateMutation.mutateAsync({ id: budgetId as string, changes });
        }
        return createMutation.mutateAsync({
          categoryId: values.categoryId === "" ? null : values.categoryId,
          month: values.month,
          amountLimit,
          ...(values.threshold !== "" ? { alertThreshold: Number(values.threshold) } : {}),
        });
      }}
      onDelete={
        editing
          ? () =>
              deleteMutation.mutateAsync(budgetId as string).then(() => {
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
  budgetId?: string;
  existing?: Budget;
  defaultValues: BudgetFormValues;
  categories: { id: string; name: string; color: string }[];
  submitting: boolean;
  onSubmit: (values: BudgetFormValues) => Promise<unknown>;
  onDelete?: () => Promise<unknown>;
  serverError: string | null;
  onDone: () => void;
}

function BudgetForm(props: FormProps) {
  const { colors } = useTheme();
  const {
    control,
    handleSubmit,
    setValue,
    formState: { isSubmitting },
  } = useForm<BudgetFormValues>({
    resolver: zodResolver(budgetSchema),
    defaultValues: props.defaultValues,
  });

  const selectedMonth = useWatch({ control, name: "month" });
  const [deleteArmed, setDeleteArmed] = useState(false);

  const submit = handleSubmit(async (values) => {
    try {
      await props.onSubmit(values);
      props.onDone();
    } catch {
      // Server errors surface through the mutation state (serverError banner).
    }
  });

  const handleDelete = async () => {
    if (!props.onDelete) {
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
    <Screen scroll>
      <Text style={[styles.title, { color: colors.text }]}>
        {props.editing ? t("budgetForm.title.edit") : t("budgetForm.title.create")}
      </Text>

      <View style={styles.form}>
        <ErrorBanner message={props.serverError} />

        {props.editing && props.existing ? (
          <View style={[styles.readOnly, { borderColor: colors.border }]}>
            <Text style={[styles.readOnlyTitle, { color: colors.text }]}>
              {props.existing.category?.name ?? t("budgetForm.totalCategory")}
            </Text>
            <Text style={{ color: colors.textMuted }}>{monthTitleFr(props.existing.month)}</Text>
            <Text style={[styles.readOnlyHint, { color: colors.textMuted }]}>
              {t("budgetForm.readOnlyHint")}
            </Text>
          </View>
        ) : (
          <>
            <Text style={[styles.label, { color: colors.text }]}>
              {t("budgetForm.categoryLabel")}
            </Text>
            <Controller
              control={control}
              name="categoryId"
              render={({ field: { onChange, value } }) => (
                <View style={styles.categoryWrap}>
                  <Pressable
                    onPress={() => onChange("")}
                    accessibilityRole="button"
                    accessibilityLabel={t("budgetForm.totalCategory")}
                    accessibilityState={{ selected: value === "" }}
                    style={[
                      styles.categoryChip,
                      {
                        backgroundColor: value === "" ? colors.primaryMuted : colors.surface,
                        borderColor: value === "" ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text style={{ color: colors.text, fontSize: 13 }}>
                      {t("budgetForm.totalCategory")}
                    </Text>
                  </Pressable>
                  {props.categories.map((category) => {
                    const active = value === category.id;
                    return (
                      <Pressable
                        key={category.id}
                        onPress={() => onChange(category.id)}
                        accessibilityRole="button"
                        accessibilityLabel={category.name}
                        accessibilityState={{ selected: active }}
                        style={[
                          styles.categoryChip,
                          {
                            backgroundColor: active ? colors.primaryMuted : colors.surface,
                            borderColor: active ? colors.primary : colors.border,
                          },
                        ]}
                      >
                        <View style={[styles.categoryDot, { backgroundColor: category.color }]} />
                        <Text style={{ color: colors.text, fontSize: 13 }}>{category.name}</Text>
                      </Pressable>
                    );
                  })}
                </View>
              )}
            />

            <Text style={[styles.label, { color: colors.text }]}>{t("budgetForm.monthLabel")}</Text>
            <View style={styles.monthRow}>
              <Pressable
                onPress={() => {
                  if (selectedMonth > EARLIEST_MONTH) {
                    setValue("month", shiftMonthKey(selectedMonth, -1));
                  }
                }}
                accessibilityRole="button"
                accessibilityLabel={t("budgets.previousMonth")}
                disabled={selectedMonth <= EARLIEST_MONTH}
                style={[styles.arrow, { borderColor: colors.border }]}
              >
                <Text style={[styles.arrowText, { color: colors.text }]}>‹</Text>
              </Pressable>
              <Text style={[styles.monthTitle, { color: colors.text }]}>
                {monthTitleFr(selectedMonth)}
              </Text>
              <Pressable
                onPress={() => {
                  if (selectedMonth < LATEST_MONTH) {
                    setValue("month", shiftMonthKey(selectedMonth, 1));
                  }
                }}
                accessibilityRole="button"
                accessibilityLabel={t("budgets.nextMonth")}
                disabled={selectedMonth >= LATEST_MONTH}
                style={[styles.arrow, { borderColor: colors.border }]}
              >
                <Text style={[styles.arrowText, { color: colors.text }]}>›</Text>
              </Pressable>
            </View>
          </>
        )}

        <Controller
          control={control}
          name="limit"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("budgetForm.limitLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              keyboardType="decimal-pad"
              autoCapitalize="none"
              accessibilityHint={t("budgetForm.limitHint")}
            />
          )}
        />
        <Text style={[styles.hint, { color: colors.textMuted }]}>{t("budgetForm.limitHint")}</Text>

        <Controller
          control={control}
          name="threshold"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("budgetForm.thresholdLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              keyboardType="number-pad"
              accessibilityHint={t("budgetForm.thresholdHint")}
            />
          )}
        />
        <Text style={[styles.hint, { color: colors.textMuted }]}>
          {t("budgetForm.thresholdHint")}
        </Text>

        <View style={styles.spacer} />
        <Button
          title={props.editing ? t("budgetForm.submit.edit") : t("budgetForm.submit.create")}
          onPress={() => void submit()}
          loading={isSubmitting || props.submitting}
        />

        {props.onDelete !== undefined && (
          <Button
            title={deleteArmed ? t("budgetForm.confirmDelete") : t("budgetForm.delete")}
            onPress={() => void handleDelete()}
            variant="danger"
            loading={props.submitting}
          />
        )}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 24, fontWeight: "700", marginTop: 8, marginBottom: 16 },
  form: { gap: 6 },
  label: { fontSize: 14, fontWeight: "600", marginTop: 10 },
  hint: { fontSize: 12, marginBottom: 4 },
  readOnly: {
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    gap: 4,
    marginTop: 4,
  },
  readOnlyTitle: { fontSize: 16, fontWeight: "700" },
  readOnlyHint: { fontSize: 12, marginTop: 4 },
  categoryWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 6 },
  categoryChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  categoryDot: { width: 10, height: 10, borderRadius: 5 },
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
  spacer: { height: 12 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 12 },
});
