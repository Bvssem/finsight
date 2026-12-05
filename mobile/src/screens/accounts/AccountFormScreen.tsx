/**
 * Account entry form (create + edit) — French UI, React Hook Form + zod.
 * Name, type chips (Espèces/Banque/Carte/Épargne), optional entity picker,
 * signed opening balance (French comma, overdrafts allowed) and, in edit
 * mode, an archive switch plus a two-press delete.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { ActivityIndicator, Pressable, StyleSheet, Switch, Text, View } from "react-native";
import { z } from "zod";
import type { AccountType } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import {
  useAccount,
  useCreateAccount,
  useDeleteAccount,
  useUpdateAccount,
} from "../../hooks/useAccounts";
import { useEntities } from "../../hooks/useEntities";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { AccountFormScreenProps } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { parseSignedAmountInput, toApiAmount } from "../../utils/money";

const TYPES: { value: AccountType; label: string }[] = [
  { value: "cash", label: t("accounts.type.cash") },
  { value: "bank", label: t("accounts.type.bank") },
  { value: "card", label: t("accounts.type.card") },
  { value: "savings", label: t("accounts.type.savings") },
];

const accountSchema = z.object({
  name: z.string().min(1, { error: t("accountForm.validation.nameRequired") }),
  type: z.enum(["cash", "bank", "card", "savings"]),
  entityId: z.string(), // "" = no entity
  openingBalance: z
    .string()
    .refine((value) => value === "" || parseSignedAmountInput(value) !== null, {
      error: t("accountForm.validation.balanceInvalid"),
    }),
});

type AccountFormValues = z.infer<typeof accountSchema>;

export function AccountFormScreen({ navigation, route }: AccountFormScreenProps) {
  const accountId = route.params?.accountId;
  const editing = accountId !== undefined;
  const { colors } = useTheme();

  const entitiesQuery = useEntities();
  const existingQuery = useAccount(editing ? accountId : undefined);
  const createMutation = useCreateAccount();
  const updateMutation = useUpdateAccount();
  const deleteMutation = useDeleteAccount();

  if (editing && (existingQuery.isPending || existingQuery.data === undefined)) {
    return (
      <Screen>
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
          <Text style={{ color: colors.textMuted }}>{t("accountForm.loadingAccount")}</Text>
        </View>
      </Screen>
    );
  }

  const existing = existingQuery.data;

  return (
    <AccountForm
      key={accountId ?? "create"}
      editing={editing}
      accountId={accountId}
      existingArchived={existing?.archived ?? false}
      defaultValues={{
        name: existing?.name ?? "",
        type: existing?.type ?? "bank",
        entityId: existing?.entity?.id ?? "",
        openingBalance: existing ? existing.openingBalance.replace(".", ",") : "",
      }}
      entities={entitiesQuery.data ?? []}
      submitting={createMutation.isPending || updateMutation.isPending || deleteMutation.isPending}
      onSubmit={(values, archived) => {
        const input = {
          name: values.name.trim(),
          type: values.type,
          entityId: values.entityId === "" ? null : values.entityId,
          ...(values.openingBalance !== ""
            ? {
                openingBalance: toApiAmount(
                  parseSignedAmountInput(values.openingBalance) as number,
                ),
              }
            : {}),
        };
        if (editing) {
          return updateMutation.mutateAsync({
            id: accountId as string,
            changes: { ...input, archived },
          });
        }
        return createMutation.mutateAsync(input);
      }}
      onDelete={
        editing
          ? () =>
              deleteMutation.mutateAsync(accountId as string).then(() => {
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
  accountId?: string;
  existingArchived: boolean;
  defaultValues: AccountFormValues;
  entities: { id: string; name: string; kind: string }[];
  submitting: boolean;
  onSubmit: (values: AccountFormValues, archived: boolean) => Promise<unknown>;
  onDelete?: () => Promise<unknown>;
  serverError: string | null;
  onDone: () => void;
}

function AccountForm(props: FormProps) {
  const { colors } = useTheme();
  const {
    control,
    handleSubmit,
    watch,
    formState: { isSubmitting },
  } = useForm<AccountFormValues>({
    resolver: zodResolver(accountSchema),
    defaultValues: props.defaultValues,
  });

  const [archived, setArchived] = useState(props.existingArchived);
  const [deleteArmed, setDeleteArmed] = useState(false);
  const selectedType = watch("type");
  const selectedEntity = watch("entityId");

  const submit = handleSubmit(async (values) => {
    try {
      await props.onSubmit(values, archived);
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
        {props.editing ? t("accountForm.title.edit") : t("accountForm.title.create")}
      </Text>

      <View style={styles.form}>
        <ErrorBanner message={props.serverError} />

        <Controller
          control={control}
          name="name"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("accountForm.nameLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              autoCapitalize="sentences"
            />
          )}
        />

        <Text style={[styles.label, { color: colors.text }]}>{t("accountForm.typeLabel")}</Text>
        <Controller
          control={control}
          name="type"
          render={({ field: { onChange } }) => (
            <View style={styles.chipWrap}>
              {TYPES.map(({ value, label }) => {
                const active = selectedType === value;
                return (
                  <Pressable
                    key={value}
                    onPress={() => onChange(value)}
                    accessibilityRole="button"
                    accessibilityLabel={label}
                    accessibilityState={{ selected: active }}
                    style={[
                      styles.chip,
                      {
                        backgroundColor: active ? colors.primaryMuted : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text style={{ color: colors.text, fontSize: 13 }}>{label}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        />

        <Text style={[styles.label, { color: colors.text }]}>{t("accountForm.entityLabel")}</Text>
        <Controller
          control={control}
          name="entityId"
          render={({ field: { onChange } }) => (
            <View style={styles.chipWrap}>
              <Pressable
                onPress={() => onChange("")}
                accessibilityRole="button"
                accessibilityLabel={t("accountForm.noEntity")}
                accessibilityState={{ selected: selectedEntity === "" }}
                style={[
                  styles.chip,
                  {
                    backgroundColor: selectedEntity === "" ? colors.primaryMuted : colors.surface,
                    borderColor: selectedEntity === "" ? colors.primary : colors.border,
                  },
                ]}
              >
                <Text style={{ color: colors.text, fontSize: 13 }}>
                  {t("accountForm.noEntity")}
                </Text>
              </Pressable>
              {props.entities.map((entity) => {
                const active = selectedEntity === entity.id;
                return (
                  <Pressable
                    key={entity.id}
                    onPress={() => onChange(entity.id)}
                    accessibilityRole="button"
                    accessibilityLabel={entity.name}
                    accessibilityState={{ selected: active }}
                    style={[
                      styles.chip,
                      {
                        backgroundColor: active ? colors.primaryMuted : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text style={{ color: colors.text, fontSize: 13 }}>{entity.name}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        />

        <Controller
          control={control}
          name="openingBalance"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("accountForm.openingBalanceLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              keyboardType="numbers-and-punctuation"
              autoCapitalize="none"
              accessibilityHint={t("accountForm.openingBalanceHint")}
            />
          )}
        />
        <Text style={[styles.hint, { color: colors.textMuted }]}>
          {t("accountForm.openingBalanceHint")}
        </Text>

        {props.editing ? (
          <View style={[styles.switchRow, { borderColor: colors.border }]}>
            <Text style={{ color: colors.text, flex: 1, fontSize: 14 }}>
              {t("accountForm.archivedLabel")}
            </Text>
            <Switch
              value={archived}
              onValueChange={setArchived}
              trackColor={{ true: colors.primary, false: colors.border }}
              accessibilityLabel={t("accountForm.archivedLabel")}
            />
          </View>
        ) : null}

        <View style={styles.spacer} />
        <Button
          title={props.editing ? t("accountForm.submit.edit") : t("accountForm.submit.create")}
          onPress={() => void submit()}
          loading={isSubmitting || props.submitting}
        />

        {props.onDelete !== undefined ? (
          <Button
            title={deleteArmed ? t("accountForm.confirmDelete") : t("accountForm.delete")}
            onPress={() => void handleDelete()}
            variant="danger"
            loading={props.submitting}
          />
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 24, fontWeight: "700", marginTop: 8, marginBottom: 16 },
  form: { gap: 6 },
  label: { fontSize: 14, fontWeight: "600", marginTop: 10 },
  hint: { fontSize: 12, marginBottom: 4 },
  chipWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 6 },
  chip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
    marginTop: 10,
  },
  spacer: { height: 12 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 12 },
});
