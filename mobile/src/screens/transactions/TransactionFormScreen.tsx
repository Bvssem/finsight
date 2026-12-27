/**
 * Transaction entry form (create + edit) — French UI, React Hook Form + zod.
 * Amounts accept the French decimal comma and are sent with exactly 3
 * decimals; the date field uses DD/MM/YYYY. Task 10: an optional location
 * can be attached with expo-location (foreground permission asked on tap,
 * never on mount) and is removed as easily as it was captured.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import * as Location from "expo-location";
import { Controller, useForm, useWatch } from "react-hook-form";
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { z } from "zod";
import type { TransactionScope, TransactionType } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { useAccounts } from "../../hooks/useAccounts";
import { useCategories } from "../../hooks/useCategories";
import { useCategorySuggestions, useScopeSuggestion } from "../../hooks/useMl";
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
  // "none" is the in-form representation of "no scope" (task 9).
  scope: z.enum(["none", "personal", "professional"]),
});

type TransactionFormValues = z.infer<typeof transactionSchema>;

/** A captured WGS84 position (always a complete pair). */
export interface LocationValue {
  lat: number;
  lng: number;
}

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
        scope: existing?.scope ?? "none",
      }}
      defaultLocation={
        existing?.latitude != null && existing?.longitude != null
          ? { lat: existing.latitude, lng: existing.longitude }
          : null
      }
      categories={categoriesQuery.data ?? []}
      categoriesLoading={categoriesQuery.isPending}
      accounts={accountsQuery.data?.items ?? []}
      submitting={createMutation.isPending || updateMutation.isPending}
      onSubmit={(values, location) => {
        const payload = {
          type: values.type,
          amount: toApiAmount(parseAmountInput(values.amount) as number),
          categoryId: values.categoryId === "" ? null : values.categoryId,
          accountId: values.accountId === "" ? null : values.accountId,
          note: values.note.trim() === "" ? null : values.note.trim(),
          date: frDateToIso(values.date),
          scope: values.scope === "none" ? null : values.scope,

          latitude: location === null ? null : location.lat,
          longitude: location === null ? null : location.lng,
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
  defaultLocation: LocationValue | null;
  categories: { id: string; name: string; kind: TransactionType; color: string }[];
  categoriesLoading: boolean;
  accounts: { id: string; name: string; type: string }[];
  submitting: boolean;
  onSubmit: (values: TransactionFormValues, location: LocationValue | null) => Promise<unknown>;
  serverError: string | null;
  onDone: () => void;
}

/** Scope chip options (task 9); "none" maps to no scope on submit. */
const SCOPE_OPTIONS: { key: "none" | TransactionScope; label: string }[] = [
  { key: "none", label: t("ml.scope.none") },
  { key: "personal", label: t("ml.scope.personal") },
  { key: "professional", label: t("ml.scope.professional") },
];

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

  // Optional location (Task 10): captured as an atomic pair from
  // expo-location, kept outside react-hook-form because it has no typed
  // input field — the capture/clear buttons are the whole editing surface.
  const [location, setLocation] = useState<LocationValue | null>(props.defaultLocation);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);

  async function captureLocation() {
    setLocationError(null);
    setLocating(true);
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) {
        setLocationError(t("transactionForm.location.permissionDenied"));
        return;
      }
      const position = await Location.getCurrentPositionAsync({});
      setLocation({ lat: position.coords.latitude, lng: position.coords.longitude });
    } catch {
      setLocationError(t("transactionForm.location.unavailable"));
    } finally {
      setLocating(false);
    }
  }

  const selectedType = useWatch({ control, name: "type" });
  const noteValue = useWatch({ control, name: "note" });
  const scopeValue = useWatch({ control, name: "scope" });
  const relevantCategories = props.categories.filter((c) => c.kind === selectedType);

  // ML smart categorization (Sprint 8): debounced suggestions for the note
  // being typed; tapping a chip applies the category to the form.
  const mlQuery = useCategorySuggestions(noteValue ?? "", selectedType);
  const suggestions = mlQuery.trained
    ? mlQuery.suggestions.filter((item) => item.kind === selectedType)
    : [];

  // Scope suggestion (task 9): appears while no scope is chosen yet; tapping
  // it applies the suggestion, picking a chip by hand is the correction.
  const scopeQuery = useScopeSuggestion(noteValue ?? "");
  const scopeSuggestion =
    scopeValue === "none" && scopeQuery.suggestion !== null && scopeQuery.suggestion.scope !== null
      ? scopeQuery.suggestion
      : null;

  const submit = handleSubmit(async (values) => {
    try {
      await props.onSubmit(values, location);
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

        <Text style={[styles.label, { color: colors.text }]}>{t("ml.scope.label")}</Text>
        <Controller
          control={control}
          name="scope"
          render={({ field: { onChange, value } }) => (
            <View style={styles.categoryWrap}>
              {SCOPE_OPTIONS.map((option) => {
                const active = value === option.key;
                return (
                  <Pressable
                    key={option.key}
                    onPress={() => onChange(option.key)}
                    accessibilityRole="button"
                    accessibilityLabel={option.label}
                    accessibilityState={{ selected: active }}
                    style={[
                      styles.categoryChip,
                      {
                        backgroundColor: active ? colors.primaryMuted : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text style={{ color: colors.text, fontSize: 13 }}>{option.label}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        />
        {scopeSuggestion !== null ? (
          <View style={styles.suggestionRow}>
            <Text style={{ color: colors.textMuted, fontSize: 12 }}>
              {t("ml.scope.suggestion")}
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t("ml.scope.applySuggestion")}
              onPress={() => setValue("scope", scopeSuggestion.scope as TransactionScope)}
              style={[
                styles.suggestionChip,
                {
                  backgroundColor:
                    scopeSuggestion.scope === "professional" ? colors.primary : colors.success,
                },
              ]}
            >
              <Text style={{ color: "#FFFFFF", fontSize: 12 }}>
                {`${scopeLabel(scopeSuggestion.scope as TransactionScope)} · ${Math.round(
                  (scopeSuggestion.confidence ?? 0) * 100,
                )} %`}
              </Text>
            </Pressable>
          </View>
        ) : null}

        <Text style={[styles.label, { color: colors.text }]}>
          {t("transactionForm.location.label")}
        </Text>
        {location === null ? (
          <Button
            title={t("transactionForm.location.capture")}
            onPress={() => void captureLocation()}
            loading={locating}
            variant="secondary"
          />
        ) : (
          <View style={styles.locationRow}>
            <View
              style={[styles.locationChip, { backgroundColor: colors.primaryMuted }]}
              accessibilityLabel={t("transactionForm.location.captured")}
            >
              <Text style={{ color: colors.text, fontSize: 13 }}>
                {`${location.lat.toFixed(4)}, ${location.lng.toFixed(4)}`}
              </Text>
            </View>
            <Pressable
              onPress={() => setLocation(null)}
              accessibilityRole="button"
              accessibilityLabel={t("transactionForm.location.remove")}
              style={styles.removeLocation}
            >
              <Text style={{ color: colors.danger, fontSize: 13 }}>
                {t("transactionForm.location.remove")}
              </Text>
            </Pressable>
          </View>
        )}
        {locationError !== null ? <ErrorBanner message={locationError} /> : null}
        <Text style={[styles.hint, { color: colors.textMuted }]}>
          {t("transactionForm.location.hint")}
        </Text>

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

/** French label of one scope value. */
function scopeLabel(scope: TransactionScope): string {
  return scope === "professional" ? t("ml.scope.professional") : t("ml.scope.personal");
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
  locationRow: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 6 },
  locationChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
  },
  removeLocation: { paddingHorizontal: 8, paddingVertical: 8 },
});
