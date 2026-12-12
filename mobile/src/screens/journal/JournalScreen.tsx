/**
 * Journal screen (French UI): the immutable double-entry ledger — a guided
 * entry form (débit/credit accounts, optional VAT at the user's configured
 * rates) and the entry list with every line spelled out. Phase 6: an
 * « Extourner » action on every reversible entry (badges on linked ones),
 * « Charger plus » pagination and the offline banner.
 */
import { useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { StaleDataBanner } from "../../components/ui/StaleDataBanner";
import { TextField } from "../../components/ui/TextField";
import {
  useCreateJournalEntry,
  useJournalEntries,
  useLedgerAccounts,
  useReverseJournalEntry,
  useVatRates,
} from "../../hooks/useAccounting";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import { formatDateFr, frDateToIso, isValidFrDate, todayFrDate } from "../../utils/dates";
import { formatTnd, parseAmountInput, toApiAmount } from "../../utils/money";
import { useTheme } from "../../theme/ThemeProvider";
import type { LedgerAccount } from "../../api/types";

type VatSide = "debit" | "credit";

export function JournalScreen() {
  const { colors } = useTheme();
  const chartQuery = useLedgerAccounts();
  const entriesQuery = useJournalEntries();
  const vatRatesQuery = useVatRates();
  const chart: LedgerAccount[] = chartQuery.data ?? [];
  const entries = entriesQuery.data?.pages.flatMap((page) => page.items) ?? [];
  // Phase 6: the chips follow the user's configured rates (default 7/13/19).
  const vatOptions: { key: string; rate: number | null }[] = [
    { key: "none", rate: null },
    ...(vatRatesQuery.data ?? [7, 13, 19]).map((rate) => ({
      key: String(rate),
      rate,
    })),
  ];

  const createMutation = useCreateJournalEntry();
  const reverseMutation = useReverseJournalEntry();
  const [reverseError, setReverseError] = useState<string | null>(null);
  const [reverseDone, setReverseDone] = useState<string | null>(null);
  const [date, setDate] = useState(todayFrDate());
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [amount, setAmount] = useState("");
  const [debitId, setDebitId] = useState<string | null>(null);
  const [creditId, setCreditId] = useState<string | null>(null);
  const [vatRate, setVatRate] = useState<number | null>(null);
  const [vatAmount, setVatAmount] = useState("");
  const [vatSide, setVatSide] = useState<VatSide>("debit");
  const [formError, setFormError] = useState<string | null>(null);
  const [formDone, setFormDone] = useState<string | null>(null);

  const rawChart = chartQuery.data;
  const vatAccount = useMemo(
    () => (rawChart ?? []).find((item) => item.code === "436"),
    [rawChart],
  );

  const submit = async () => {
    setFormError(null);
    setFormDone(null);
    if (!isValidFrDate(date)) {
      setFormError(t("transactionForm.validation.dateInvalid"));
      return;
    }
    const amountNumber = parseAmountInput(amount);
    if (amountNumber === null) {
      setFormError(t("transactionForm.validation.amountInvalid"));
      return;
    }
    if (debitId === null || creditId === null) {
      setFormError(t("journal.validation.accountsRequired"));
      return;
    }
    if (debitId === creditId) {
      setFormError(t("journal.validation.sameAccount"));
      return;
    }
    let vatNumber: number | null = null;
    if (vatRate !== null) {
      if (vatAccount === undefined) {
        setFormError(t("journal.validation.noVatAccount"));
        return;
      }
      vatNumber = parseAmountInput(vatAmount);
      if (vatNumber === null) {
        setFormError(t("journal.validation.vatAmountInvalid"));
        return;
      }
    }

    const amountText = toApiAmount(amountNumber);
    const lines =
      vatRate === null || vatNumber === null
        ? [
            { accountId: debitId, debit: amountText },
            { accountId: creditId, credit: amountText },
          ]
        : vatAccount === undefined
          ? null
          : vatSide === "debit"
            ? [
                // Purchase style: HT + VAT on the debit side, supplier credited TTC.
                {
                  accountId: debitId,
                  debit: amountText,
                  vatRate,
                  vatAmount: toApiAmount(vatNumber),
                },
                { accountId: vatAccount.id, debit: toApiAmount(vatNumber) },
                { accountId: creditId, credit: toApiAmount(amountNumber + vatNumber) },
              ]
            : [
                // Sale style: client debited TTC, HT + VAT on the credit side.
                { accountId: debitId, debit: toApiAmount(amountNumber + vatNumber) },
                {
                  accountId: creditId,
                  credit: amountText,
                  vatRate,
                  vatAmount: toApiAmount(vatNumber),
                },
                { accountId: vatAccount.id, credit: toApiAmount(vatNumber) },
              ];
    if (lines === null) {
      setFormError(t("journal.validation.noVatAccount"));
      return;
    }

    try {
      await createMutation.mutateAsync({
        date: frDateToIso(date),
        lines,
        reference: reference.trim() === "" ? null : reference.trim(),
        note: note.trim() === "" ? null : note.trim(),
      });
      setFormDone(t("journal.created"));
      setAmount("");
      setVatAmount("");
      setReference("");
      setNote("");
      setVatRate(null);
    } catch {
      setFormError(mapApiErrorToFrench(createMutation.error));
    }
  };

  const reverseEntry = async (entryId: string) => {
    setReverseError(null);
    setReverseDone(null);
    try {
      await reverseMutation.mutateAsync(entryId);
      setReverseDone(t("journal.reverseDone"));
    } catch {
      setReverseError(mapApiErrorToFrench(reverseMutation.error));
    }
  };

  const accountChip = (
    account: LedgerAccount,
    selected: string | null,
    onSelect: (id: string) => void,
  ) => {
    const active = selected === account.id;
    return (
      <Pressable
        key={account.id}
        onPress={() => onSelect(account.id)}
        accessibilityRole="button"
        accessibilityLabel={`${account.code} ${account.name}`}
        accessibilityState={{ selected: active }}
        style={[
          styles.chip,
          {
            backgroundColor: active ? colors.primary : colors.surface,
            borderColor: active ? colors.primary : colors.border,
          },
        ]}
      >
        <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 12 }}>
          {account.code} · {account.name}
        </Text>
      </Pressable>
    );
  };

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("journal.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("journal.subtitle")}</Text>

      <StaleDataBanner cachedAt={entriesQuery.cachedAt} />

      <Text style={[styles.section, { color: colors.primary }]}>{t("journal.newEntry")}</Text>
      <TextField
        label={t("journal.dateLabel")}
        value={date}
        onChangeText={setDate}
        autoCapitalize="none"
        accessibilityHint={t("transactionForm.dateLabel")}
      />
      <TextField
        label={t("journal.referenceLabel")}
        value={reference}
        onChangeText={setReference}
        autoCapitalize="none"
      />
      <TextField
        label={t("journal.amountLabel")}
        value={amount}
        onChangeText={(value) => {
          setAmount(value);
          setFormDone(null);
        }}
        keyboardType="decimal-pad"
        accessibilityHint={t("transactionForm.amountHint")}
      />

      <Text style={[styles.chipLabel, { color: colors.text }]}>{t("journal.debitAccount")}</Text>
      <View style={styles.chipRow}>
        {chart.map((account) => accountChip(account, debitId, setDebitId))}
      </View>
      <Text style={[styles.chipLabel, { color: colors.text }]}>{t("journal.creditAccount")}</Text>
      <View style={styles.chipRow}>
        {chart.map((account) => accountChip(account, creditId, setCreditId))}
      </View>

      <Text style={[styles.chipLabel, { color: colors.text }]}>{t("journal.vatLabel")}</Text>
      <View style={styles.chipRow}>
        {vatOptions.map((option) => {
          const active = vatRate === option.rate;
          const label = option.rate === null ? t("journal.vatNone") : `${option.rate} %`;
          return (
            <Pressable
              key={option.key}
              onPress={() => {
                setVatRate(option.rate);
                setFormDone(null);
              }}
              accessibilityRole="button"
              accessibilityLabel={label}
              accessibilityState={{ selected: active }}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? colors.primary : colors.surface,
                  borderColor: active ? colors.primary : colors.border,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 12 }}>
                {label}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {vatRate !== null ? (
        <>
          <TextField
            label={t("journal.vatAmountLabel")}
            value={vatAmount}
            onChangeText={(value) => {
              setVatAmount(value);
              setFormDone(null);
            }}
            keyboardType="decimal-pad"
            accessibilityHint={t("transactionForm.amountHint")}
          />
          <Text style={[styles.chipLabel, { color: colors.text }]}>
            {t("journal.vatAppliesTo")}
          </Text>
          <View style={styles.chipRow}>
            {(["debit", "credit"] as const).map((side) => {
              const active = vatSide === side;
              const label = side === "debit" ? t("journal.debitSide") : t("journal.creditSide");
              return (
                <Pressable
                  key={side}
                  onPress={() => setVatSide(side)}
                  accessibilityRole="button"
                  accessibilityLabel={label}
                  accessibilityState={{ selected: active }}
                  style={[
                    styles.chip,
                    {
                      backgroundColor: active ? colors.primary : colors.surface,
                      borderColor: active ? colors.primary : colors.border,
                    },
                  ]}
                >
                  <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 12 }}>
                    {label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </>
      ) : null}
      <TextField label={t("journal.noteLabel")} value={note} onChangeText={setNote} multiline />
      <Button
        title={t("journal.submit")}
        onPress={() => void submit()}
        loading={createMutation.isPending}
      />
      <ErrorBanner message={formError} />
      {formDone !== null ? (
        <Text style={[styles.success, { color: colors.success }]}>{formDone}</Text>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>{t("journal.historySection")}</Text>
      {chartQuery.isPending || entriesQuery.isPending ? (
        <View style={styles.center}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : entriesQuery.isError ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.textMuted }]}>{t("common.error")}</Text>
          <Button
            title={t("common.retry")}
            onPress={() => void entriesQuery.refetch()}
            variant="secondary"
          />
        </View>
      ) : entries.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>{t("journal.emptyTitle")}</Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("journal.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={entries}
          keyExtractor={(item) => item.id}
          scrollEnabled={false}
          renderItem={({ item }) => (
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <View style={styles.cardHeader}>
                <Text style={[styles.cardTitle, { color: colors.text }]}>
                  {formatDateFr(item.date)}
                  {item.reference !== null ? ` · ${item.reference}` : ""}
                </Text>
                <Text style={[styles.cardTotal, { color: colors.primary }]}>
                  {formatTnd(item.total)}
                </Text>
              </View>
              {item.note !== null ? (
                <Text style={[styles.cardMeta, { color: colors.textMuted }]}>{item.note}</Text>
              ) : null}
              {item.lines.map((line) => (
                <Text
                  key={`${item.id}-${line.accountId}-${line.debit}-${line.credit}`}
                  style={[styles.cardMeta, { color: colors.text }]}
                >
                  {line.code} — {line.name} ·{" "}
                  {Number(line.debit) > 0
                    ? `${t("journal.debitShort")} ${formatTnd(line.debit)}`
                    : `${t("journal.creditShort")} ${formatTnd(line.credit)}`}
                  {line.vatRate !== null ? ` · TVA ${line.vatRate} %` : ""}
                </Text>
              ))}
              {item.reversedBy != null ? (
                <Text style={[styles.badge, { color: colors.textMuted }]}>
                  {t("journal.reversedBadge")}
                </Text>
              ) : item.reversalOf != null ? (
                <Text style={[styles.badge, { color: colors.warning }]}>
                  {t("journal.reversalBadge")}
                </Text>
              ) : (
                <Pressable
                  onPress={() => void reverseEntry(item.id)}
                  accessibilityRole="button"
                  accessibilityLabel={t("journal.reverseAction")}
                  style={[styles.reverseChip, { borderColor: colors.danger }]}
                >
                  <Text style={[styles.reverseText, { color: colors.danger }]}>
                    {t("journal.reverseAction")}
                  </Text>
                </Pressable>
              )}
            </View>
          )}
        />
      )}
      {entriesQuery.hasNextPage ? (
        <Button
          title={t("journal.loadMore")}
          onPress={() => void entriesQuery.fetchNextPage()}
          loading={entriesQuery.isFetchingNextPage}
          variant="secondary"
        />
      ) : null}
      <ErrorBanner message={reverseError} />
      {reverseDone !== null ? (
        <Text style={[styles.success, { color: colors.success }]}>{reverseDone}</Text>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  chipLabel: { fontSize: 14, fontWeight: "600", marginTop: 4 },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  center: { alignItems: "center", paddingVertical: 32, gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14 },
  success: { fontSize: 13, fontWeight: "600" },
  card: { borderRadius: 12, padding: 14, gap: 6 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  cardTotal: { fontSize: 15, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
  badge: { fontSize: 11, fontWeight: "700", textTransform: "uppercase" },
  reverseChip: {
    alignSelf: "flex-start",
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 6,
    marginTop: 2,
  },
  reverseText: { fontSize: 12, fontWeight: "600" },
});
