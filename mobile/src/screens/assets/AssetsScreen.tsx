/**
 * Assets screen (French UI): fixed assets (immobilisations) with their live
 * linear depreciation summary, a registration form and deletion.
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { useAssets, useCreateAsset, useDeleteAsset } from "../../hooks/useAssets";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import { formatDateFr, frDateToIso, isValidFrDate, todayFrDate } from "../../utils/dates";
import { formatTnd, parseAmountInput, toApiAmount } from "../../utils/money";
import { useTheme } from "../../theme/ThemeProvider";

export function AssetsScreen() {
  const { colors } = useTheme();
  const query = useAssets();
  const assets = query.data ?? [];
  const createMutation = useCreateAsset();
  const deleteMutation = useDeleteAsset();

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [purchaseValue, setPurchaseValue] = useState("");
  const [salvageValue, setSalvageValue] = useState("");
  const [purchaseDate, setPurchaseDate] = useState(todayFrDate());
  const [usefulYears, setUsefulYears] = useState("5");
  const [formError, setFormError] = useState<string | null>(null);

  const submit = async () => {
    setFormError(null);
    if (name.trim() === "") {
      setFormError(t("entities.validation.nameRequired"));
      return;
    }
    const value = parseAmountInput(purchaseValue);
    if (value === null) {
      setFormError(t("transactionForm.validation.amountInvalid"));
      return;
    }
    if (salvageValue.trim() !== "" && parseAmountInput(salvageValue) === null) {
      setFormError(t("accounting.salvageInvalid"));
      return;
    }
    if (!isValidFrDate(purchaseDate)) {
      setFormError(t("transactionForm.validation.dateInvalid"));
      return;
    }
    const years = Number(usefulYears);
    if (!Number.isInteger(years) || years < 1 || years > 50) {
      setFormError(t("assets.validation.years"));
      return;
    }
    const salvage =
      salvageValue.trim() === "" ? null : toApiAmount(parseAmountInput(salvageValue) ?? 0);
    try {
      await createMutation.mutateAsync({
        name: name.trim(),
        description: description.trim() === "" ? null : description.trim(),
        purchaseValue: toApiAmount(value),
        salvageValue: salvage,
        purchaseDate: frDateToIso(purchaseDate),
        usefulYears: years,
      });
      setName("");
      setDescription("");
      setPurchaseValue("");
      setSalvageValue("");
    } catch {
      setFormError(mapApiErrorToFrench(createMutation.error));
    }
  };

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("assets.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("assets.subtitle")}</Text>

      <Text style={[styles.section, { color: colors.primary }]}>{t("assets.newSection")}</Text>
      <TextField label={t("assets.nameLabel")} value={name} onChangeText={setName} />
      <TextField
        label={t("assets.descriptionLabel")}
        value={description}
        onChangeText={setDescription}
      />
      <TextField
        label={t("assets.purchaseValueLabel")}
        value={purchaseValue}
        onChangeText={setPurchaseValue}
        keyboardType="decimal-pad"
        accessibilityHint={t("transactionForm.amountHint")}
      />
      <TextField
        label={t("assets.salvageLabel")}
        value={salvageValue}
        onChangeText={setSalvageValue}
        keyboardType="decimal-pad"
        accessibilityHint={t("assets.salvageHint")}
      />
      <TextField
        label={t("assets.purchaseDateLabel")}
        value={purchaseDate}
        onChangeText={setPurchaseDate}
        autoCapitalize="none"
        accessibilityHint={t("transactionForm.dateLabel")}
      />
      <TextField
        label={t("assets.usefulYearsLabel")}
        value={usefulYears}
        onChangeText={setUsefulYears}
        keyboardType="number-pad"
        accessibilityHint={t("assets.usefulYearsHint")}
      />
      <Button title={t("assets.submit")} onPress={() => void submit()} loading={createMutation.isPending} />
      <ErrorBanner message={formError} />

      <Text style={[styles.section, { color: colors.primary }]}>{t("assets.listSection")}</Text>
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
      ) : assets.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>{t("assets.emptyTitle")}</Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("assets.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={assets}
          keyExtractor={(item) => item.id}
          scrollEnabled={false}
          renderItem={({ item }) => (
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <View style={styles.cardHeader}>
                <Text style={[styles.cardTitle, { color: colors.text }]}>{item.name}</Text>
                <Text style={[styles.cardValue, { color: colors.primary }]}>
                  {formatTnd(item.bookValue)}
                </Text>
              </View>
              {item.description !== null ? (
                <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                  {item.description}
                </Text>
              ) : null}
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {t("assets.purchaseValue").replace("{value}", formatTnd(item.purchaseValue))}
                {" · "}
                {formatDateFr(item.purchaseDate)}
                {" · "}
                {t("assets.usefulYearsCount").replace("{years}", String(item.usefulYears))}
              </Text>
              <Text style={[styles.cardMeta, { color: colors.text }]}>
                {t("assets.depreciation").replace(
                  "{annual}",
                  formatTnd(item.annualDepreciation),
                )}
                {" · "}
                {t("assets.accumulated").replace(
                  "{accumulated}",
                  formatTnd(item.accumulatedDepreciation),
                )}
              </Text>
              <Button
                title={t("common.delete")}
                onPress={() => void deleteMutation.mutateAsync(item.id).catch(() => undefined)}
                variant="danger"
              />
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
  card: { borderRadius: 12, padding: 14, gap: 8 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", gap: 8 },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  cardValue: { fontSize: 15, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
});
