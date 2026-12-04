/**
 * Transaction entry form (create + edit) — French UI, React Hook Form + zod.
 * Amounts accept the French decimal comma and are sent with exactly 3
 * decimals; the date field uses DD/MM/YYYY.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm, useWatch } from "react-hook-form";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { z } from "zod";
import type { TransactionType } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { useAccounts } from "../../hooks/useAccounts";
import { useCategories } from "../../hooks/useCategories";
import { useCategorySuggestions } from "../../hooks/useMl";
import {
  useCreateTransaction,
  useTransaction,
  useUpdateTransaction,
} from "../../hooks/useTransactions";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { TransactionFormScreenProps } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { frDateToIso, isValidFrDate } from "../../utils/dates";
import { MAX_AMOUNT, parseAmountInput, toApiAmount } from "../../utils/money";

const transactionSchema = z.object({
  type: z.enum(["expense", "income"]),
  amount: z
    .string()
    .min(1, { error: t("transactionForm.validation.amountRequired") })
    .refine((value) => parseAmountInput(value) !== null, {
      error: t("transactionForm.validation.amountInvalid"),
    })
    .refine((value) => (parseAmountInput(value) ?? 0) <= MAX_AMOUNT, {
      error: t("transactionForm.validation.amountTooLarge"),
    }),
  categoryId: z.string(),
  accountId: z.string(),
  note: z.string().max(500, { error: t("transactionForm.validation.noteTooLong") }),
  date: z
    .string()
    .min(1, { error: t("transactionForm.validation.dateInvalid") })
    .refine((value) => isValidFrDate(value), {
      error: t("transactionForm.validation.dateInvalid"),
    }),
});

type TransactionFormValues = z.infer<typeof transactionSchema>;

export function TransactionFormScreen({ navigation, route }: TransactionFormScreenProps) {
  const transactionId = route.params?.transactionId;
  const editing = transactionId !== undefined;
  const { colors } = useTheme();

  const categoriesQuery = useCategories();
  const accountsQuery = useAccounts(false); // active accounts only
  const existingQuery = useTransaction(editing ? transactionId : undefined);
  const createMutation = useCreateTransaction();
  const updateMutation = useUpdateTransaction();

  // In edit mode, wait for the transaction before mounting the form so the
  // default values are available at first render (no reset flicker).
  if (editing && (existingQuery.isPending || existingQuery.data === undefined)) {
    return (
      <Screen>
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
          <Text style={{ color: colors.textMuted }}>{t("transactionForm.loadingTransaction")}</Text>
        </View>
      </Screen>
    );
  }

  const existing = existingQuery.data;

  return (
    <TransactionForm
      key={transactionId ?? "create"}
      editing={editing}
      transactionId={transactionId}
      defaultValues={{
        type: existing?.type ?? "expense",
        amount: existing ? existing.amount.replace(".", ",") : "",
        categoryId: existing?.category?.id ?? "",
        accountId: existing?.account?.id ?? "",
        note: existing?.note ?? "",
        date: existing ? isoToFrDate(existing.date) : "",
      }}
      categories={categoriesQuery.data ?? []}
      categoriesLoading={categoriesQuery.isPending}
      accounts={accountsQuery.data?.items ?? []}
      submitting={createMutation.isPending || updateMutation.isPending}
      onSubmit={(values) => {
        const payload = {
          type: values.type,
          amount: toApiAmount(parseAmountInput(values.amount) as number),
          categoryId: values.categoryId === "" ? null : values.categoryId,
          accountId: values.accountId === "" ? null : values.accountId,
          note: values.note.trim() === "" ? null : values.note.trim(),
          date: frDateToIso(values.date),
        };
        if (editing) {
          return updateMutation.mutateAsync({ id: transactionId as string, changes: payload });
        }
        return createMutation.mutateAsync(payload);
      }}
      serverError={
        createMutation.isError || updateMutation.isError
          ? mapApiErrorToFrench(createMutation.error ?? updateMutation.error)
          : null
      }
      onDone={() => navigation.goBack()}
    />
  );
}

interface FormProps {
  editing: boolean;
  transactionId?: string;
  defaultValues: TransactionFormValues;
  categories: { id: string; name: string; kind: TransactionType; color: string }[];
  categoriesLoading: boolean;
  accounts: { id: string; name: string; type: string }[];
  submitting: boolean;
  onSubmit: (values: TransactionFormValues) => Promise<unknown>;
  serverError: string | null;
  onDone: () => void;
}

function TransactionForm(props: FormProps) {
  const { colors } = useTheme();
  const {
    control,
    handleSubmit,
    setValue,
    formState: { isSubmitting },
  } = useForm<TransactionFormValues>({
    resolver: zodResolver(transactionSchema),
    defaultValues: props.defaultValues,
  });

  const selectedType = useWatch({ control, name: "type" });
  const noteValue = useWatch({ control, name: "note" });
  const relevantCategories = props.categories.filter((c) => c.kind === selectedType);

  // ML smart categorization (Sprint 8): debounced suggestions for the note
  // being typed; tapping a chip applies the category to the form.
  const mlQuery = useCategorySuggestions(noteValue ?? "", selectedType);
  const suggestions = mlQuery.trained
    ? mlQuery.suggestions.filter((item) => item.kind === selectedType)
    : [];

  const submit = handleSubmit(async (values) => {
    try {
      await props.onSubmit(values);
      props.onDone();
    } catch {
      // Server errors surface through the mutation state (serverError banner);
      // the rethrown rejection is swallowed here on purpose.
    }
  });

  return (
    <Screen scroll>
      <Text style={[styles.title, { color: colors.text }]}>
        {props.editing ? t("transactionForm.title.edit") : t("transactionForm.title.create")}
      </Text>

      <View style={styles.form}>
        <ErrorBanner message={props.serverError} />

        <Text style={[styles.label, { color: colors.text }]}>{t("transactionForm.typeLabel")}</Text>
        <View style={styles.typeRow}>
          {(["expense", "income"] as const).map((type) => {
            const active = selectedType === type;
            const label =
              type === "expense" ? t("transactionForm.expense") : t("transactionForm.income");
            return (
              <Controller
                key={type}
                control={control}
                name="type"
                render={({ field: { onChange, value } }) => (
                  <Pressable
                    onPress={() => onChange(type)}
                    accessibilityRole="button"
                    accessibilityLabel={label}
                    accessibilityState={{ selected: active }}
                    style={[
                      styles.typeButton,
                      {
                        backgroundColor: active ? colors.primary : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text
                      style={{ color: active ? colors.onPrimary : colors.text, fontWeight: "600" }}
                    >
                      {label}
                    </Text>
                  </Pressable>
                )}
              />
            );
          })}
        </View>

        <Controller
          control={control}
          name="amount"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("transactionForm.amountLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              keyboardType="decimal-pad"
              autoCapitalize="none"
              accessibilityHint={t("transactionForm.amountHint")}
            />
          )}
        />
        <Text style={[styles.hint, { color: colors.textMuted }]}>
          {t("transactionForm.amountHint")}
        </Text>

        <Text style={[styles.label, { color: colors.text }]}>
          {t("transactionForm.categoryLabel")}
        </Text>
        <Controller
          control={control}
          name="categoryId"
          render={({ field: { onChange, value } }) => (
            <View style={styles.categoryWrap}>
              {relevantCategories.map((category) => {
                const active = value === category.id;
                return (
                  <Pressable
                    key={category.id}
                    onPress={() => onChange(active ? "" : category.id)}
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

        <Text style={[styles.label, { color: colors.text }]}>
          {t("transactionForm.accountLabel")}
        </Text>
        <Controller
          control={control}
          name="accountId"
          render={({ field: { onChange, value } }) => (
            <View style={styles.categoryWrap}>
              <Pressable
                onPress={() => onChange("")}
                accessibilityRole="button"
                accessibilityLabel={t("transactionForm.noAccount")}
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
                  {t("transactionForm.noAccount")}
                </Text>
              </Pressable>
              {props.accounts.map((account) => {
                const active = value === account.id;
                return (
                  <Pressable
                    key={account.id}
                    onPress={() => onChange(active ? "" : account.id)}
                    accessibilityRole="button"
                    accessibilityLabel={account.name}
                    accessibilityState={{ selected: active }}
                    style={[
                      styles.categoryChip,
                      {
                        backgroundColor: active ? colors.primaryMuted : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text style={{ color: colors.text, fontSize: 13 }}>{account.name}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        />

        <Controller
          control={control}
          name="note"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <>
              <TextField
                label={t("transactionForm.noteLabel")}
                value={value}
                onChangeText={onChange}
                onBlur={onBlur}
                error={error?.message}
                multiline
              />
              {suggestions.length > 0 ? (
                <View style={styles.suggestionRow}>
                  <Text style={{ color: colors.textMuted, fontSize: 12 }}>
                    {t("ml.suggestions")}
                  </Text>
                  <View style={styles.suggestionChips}>
                    {suggestions.map((item) => (
                      <Pressable
                        key={item.categoryId}
                        accessibilityRole="button"
                        accessibilityLabel={`${t("ml.apply")} ${item.name}`}
                        onPress={() => setValue("categoryId", item.categoryId)}
                        style={[styles.suggestionChip, { backgroundColor: item.color }]}
                      >
                        <Text style={{ color: "#FFFFFF", fontSize: 12 }}>
                          {`${item.name} · ${Math.round(item.confidence * 100)} %`}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                </View>
              ) : null}
            </>
          )}
        />

        <Controller
          control={control}
          name="date"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("transactionForm.dateLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              keyboardType="numbers-and-punctuation"
              autoCapitalize="none"
            />
          )}
        />

        <View style={styles.spacer} />
        <Button
          title={
            props.editing ? t("transactionForm.submit.edit") : t("transactionForm.submit.create")
          }
          onPress={() => void submit()}
          loading={isSubmitting || props.submitting}
        />
      </View>
    </Screen>
  );
}

/** "2026-12-01T00:00:00Z" -> "01/12/2026". */
function isoToFrDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (match === null) {
    return iso;
  }
  return `${match[3]}/${match[2]}/${match[1]}`;
}

const styles = StyleSheet.create({
  title: { fontSize: 24, fontWeight: "700", marginTop: 8, marginBottom: 16 },
  form: { gap: 6 },
  label: { fontSize: 14, fontWeight: "600", marginTop: 10 },
  hint: { fontSize: 12, marginBottom: 4 },
  typeRow: { flexDirection: "row", gap: 8, marginTop: 6 },
  typeButton: {
    flex: 1,
    borderRadius: 10,
    borderWidth: 1,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
  },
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
  suggestionRow: { marginTop: 8, gap: 6 },
  suggestionChips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  suggestionChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 14,
  },
  spacer: { height: 12 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 12 },
});
