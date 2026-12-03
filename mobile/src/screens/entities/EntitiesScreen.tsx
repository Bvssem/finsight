/**
 * Entities screen (French UI): compact CRUD for personal/professional
 * entities. An inline form at the top creates or renames; each row offers
 * edit and a two-press delete (blocked server-side while accounts still
 * reference the entity).
 */
import { useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import type { Entity, EntityKind } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { useCreateEntity, useDeleteEntity, useEntities, useUpdateEntity } from "../../hooks/useEntities";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { EntitiesNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";

const KINDS: { value: EntityKind; label: string }[] = [
  { value: "personal", label: t("entities.kind.personal") },
  { value: "professional", label: t("entities.kind.professional") },
];

function kindLabel(kind: EntityKind): string {
  return kind === "personal" ? t("entities.kind.personal") : t("entities.kind.professional");
}

export function EntitiesScreen(_: { navigation: EntitiesNavigationProp }) {
  const { colors } = useTheme();
  const query = useEntities();
  const createMutation = useCreateEntity();
  const updateMutation = useUpdateEntity();
  const deleteMutation = useDeleteEntity();
  const entities: Entity[] = query.data ?? [];

  const [name, setName] = useState("");
  const [kind, setKind] = useState<EntityKind>("personal");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const [armedDeleteId, setArmedDeleteId] = useState<string | null>(null);

  // The armed confirmation only counts while the entity still exists: a
  // refreshed list (delete succeeded elsewhere, refetch) disarms it. Derived
  // during render instead of an effect — no cascading setState.
  const armedId =
    armedDeleteId !== null && entities.some((entity) => entity.id === armedDeleteId)
      ? armedDeleteId
      : null;

  // Load a row into the form for editing.
  const startEdit = (entity: Entity) => {
    setEditingId(entity.id);
    setName(entity.name);
    setKind(entity.kind);
    setFormError(null);
  };

  const resetForm = () => {
    setEditingId(null);
    setName("");
    setKind("personal");
    setFormError(null);
  };

  const submit = async () => {
    setFormError(null);
    const trimmed = name.trim();
    if (trimmed === "") {
      setFormError(t("entities.validation.nameRequired"));
      return;
    }
    try {
      if (editingId !== null) {
        await updateMutation.mutateAsync({ id: editingId, changes: { name: trimmed, kind } });
      } else {
        await createMutation.mutateAsync({ name: trimmed, kind });
      }
      resetForm();
    } catch {
      setFormError(
        mapApiErrorToFrench(
          editingId !== null ? updateMutation.error : createMutation.error,
        ),
      );
    }
  };

  const handleDelete = async (entity: Entity) => {
    setRowError(null);
    if (armedId !== entity.id) {
      setArmedDeleteId(entity.id); // first press arms, second press confirms
      return;
    }
    try {
      await deleteMutation.mutateAsync(entity.id);
      setArmedDeleteId(null);
    } catch {
      setRowError(mapApiErrorToFrench(deleteMutation.error));
    }
  };

  return (
    <Screen scroll={false} style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("entities.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("entities.subtitle")}</Text>

      <View style={[styles.formCard, { backgroundColor: colors.surface }]}>
        <TextField
          label={t("entities.nameLabel")}
          value={name}
          onChangeText={setName}
          autoCapitalize="sentences"
        />
        <Text style={[styles.label, { color: colors.text }]}>{t("entities.kindLabel")}</Text>
        <View style={styles.kindRow} accessibilityRole="tablist">
          {KINDS.map(({ value, label }) => {
            const active = kind === value;
            return (
              <Pressable
                key={value}
                onPress={() => setKind(value)}
                accessibilityRole="button"
                accessibilityLabel={label}
                accessibilityState={{ selected: active }}
                style={[
                  styles.kindChip,
                  {
                    backgroundColor: active ? colors.primary : colors.surface,
                    borderColor: active ? colors.primary : colors.border,
                  },
                ]}
              >
                <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 13 }}>
                  {label}
                </Text>
              </Pressable>
            );
          })}
        </View>
        <View style={styles.formActions}>
          <Button
            title={
              editingId !== null ? t("entities.submit.edit") : t("entities.submit.create")
            }
            onPress={() => void submit()}
            loading={createMutation.isPending || updateMutation.isPending}
          />
          {editingId !== null ? (
            <Button
              title={t("entities.cancelEdit")}
              onPress={resetForm}
              variant="secondary"
            />
          ) : null}
        </View>
        <ErrorBanner message={formError} />
      </View>

      <ErrorBanner message={rowError} />

      {query.isPending ? (
        <View style={styles.center} accessibilityLabel={t("common.loading")}>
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
      ) : entities.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>
            {t("entities.emptyTitle")}
          </Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("entities.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={entities}
          keyExtractor={(item) => item.id}
          renderItem={({ item }) => (
            <View style={[styles.row, { backgroundColor: colors.surface }]}>
              <View style={styles.rowTexts}>
                <Text style={[styles.rowTitle, { color: colors.text }]} numberOfLines={1}>
                  {item.name}
                </Text>
                <Text style={[styles.rowSubtitle, { color: colors.textMuted }]}>
                  {kindLabel(item.kind)}
                </Text>
              </View>
              <Pressable
                onPress={() => startEdit(item)}
                accessibilityRole="button"
                accessibilityLabel={`${t("common.edit")} ${item.name}`}
                style={[styles.rowButton, { borderColor: colors.border }]}
              >
                <Text style={{ color: colors.text, fontSize: 13 }}>{t("common.edit")}</Text>
              </Pressable>
              <Pressable
                onPress={() => void handleDelete(item)}
                accessibilityRole="button"
                accessibilityLabel={`${t("entities.delete")} ${item.name}`}
                style={[
                  styles.rowButton,
                  { borderColor: armedId === item.id ? colors.danger : colors.border },
                ]}
              >
                <Text
                  style={{
                    color: armedId === item.id ? colors.danger : colors.text,
                    fontSize: 13,
                    fontWeight: armedId === item.id ? "700" : "400",
                  }}
                >
                  {armedId === item.id ? t("entities.confirmDelete") : t("entities.delete")}
                </Text>
              </Pressable>
            </View>
          )}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          contentContainerStyle={styles.listContent}
          refreshing={query.isRefetching}
          onRefresh={() => void query.refetch()}
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 12 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  formCard: { borderRadius: 12, padding: 14, gap: 8 },
  label: { fontSize: 14, fontWeight: "600" },
  kindRow: { flexDirection: "row", gap: 8 },
  kindChip: { borderRadius: 999, borderWidth: 1, paddingHorizontal: 14, paddingVertical: 8 },
  formActions: { flexDirection: "row", gap: 8, marginTop: 4 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14, textAlign: "center" },
  listContent: { paddingTop: 4, paddingBottom: 16, flexGrow: 1 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    borderRadius: 12,
    padding: 14,
    gap: 8,
  },
  rowTexts: { flex: 1, gap: 2 },
  rowTitle: { fontSize: 15, fontWeight: "600" },
  rowSubtitle: { fontSize: 13 },
  rowButton: {
    borderRadius: 10,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  separator: { height: 8 },
});
