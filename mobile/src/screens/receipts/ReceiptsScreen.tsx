/**
 * Receipts screen (French UI): photo upload, OCR scan (with TVA and
 * confidence), parsed fields, suggested transaction matches with one-tap
 * linking, and pending drafts that confirm into a transaction (Phase 3).
 * Task 11: search over filename/tags, tag + retention filters, per-document
 * tags, retention flag and pagination.
 */
import { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as ImagePicker from "expo-image-picker";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import {
  useAttachReceipt,
  useConfirmDraft,
  useCreateDraft,
  useDiscardDraft,
  useScanReceipt,
} from "../../hooks/useReceipts";
import {
  useAddDocumentTag,
  useDeleteDocument,
  useDocumentsInfinite,
  useRemoveDocumentTag,
  useUpdateDocumentRetention,
  useUploadDocument,
} from "../../hooks/useDocuments";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t, type FrKey } from "../../i18n/fr";
import { formatDateFr } from "../../utils/dates";
import { formatTnd } from "../../utils/money";
import { useTheme } from "../../theme/ThemeProvider";
import type { DocumentItem, ReceiptScan } from "../../api/types";

const STATUS_LABEL: Record<ReceiptScan["status"], FrKey> = {
  parsed: "receipts.status.parsed",
  partial: "receipts.status.partial",
  unparsed: "receipts.status.unparsed",
};

const IMAGE_TYPES = new Set(["image/jpeg", "image/png"]);

export function ReceiptsScreen() {
  const { colors } = useTheme();

  /** Draft in the search bar; applied on submit (Task 11). */
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  /** Retention filter: false = all documents, true = retention-flagged only. */
  const [retentionOnly, setRetentionOnly] = useState(false);
  /** Active tag filter (a document must carry ALL of them). */
  const [tagFilter, setTagFilter] = useState<string[]>([]);

  const query = useDocumentsInfinite({
    ...(search === "" ? {} : { q: search }),
    ...(retentionOnly ? { retention: true } : {}),
    ...(tagFilter.length > 0 ? { tags: tagFilter } : {}),
  });
  const documents: DocumentItem[] = query.data?.pages.flatMap((page) => page.items) ?? [];
  const hasNextPage = query.hasNextPage === true;
  /** Tag filter chips: the tags visible on the loaded documents. */
  const visibleTags = Array.from(new Set(documents.flatMap((item) => item.tags))).sort();

  const uploadMutation = useUploadDocument();
  const scanMutation = useScanReceipt();
  const attachMutation = useAttachReceipt();
  const deleteMutation = useDeleteDocument();
  const createDraftMutation = useCreateDraft();
  const confirmDraftMutation = useConfirmDraft();
  const discardDraftMutation = useDiscardDraft();
  const addTagMutation = useAddDocumentTag();
  const removeTagMutation = useRemoveDocumentTag();
  const retentionMutation = useUpdateDocumentRetention();

  /** Latest scan per document id (the document list stays the source of truth for links). */
  const [scans, setScans] = useState<Record<string, ReceiptScan>>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [linkDone, setLinkDone] = useState<string | null>(null);
  /** Typed dates for drafts whose scan could not read the receipt date. */
  const [draftDates, setDraftDates] = useState<Record<string, string>>({});
  /** Typed tag names per document id (Task 11). */
  const [tagDrafts, setTagDrafts] = useState<Record<string, string>>({});

  const addReceipt = async () => {
    setActionError(null);
    setLinkDone(null);
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      base64: true,
      quality: 0.85,
    });
    if (result.canceled) return;
    const asset = result.assets[0];
    const base64 = asset.base64;
    if (base64 === null || base64 === undefined || base64 === "") return;
    const filename = asset.fileName ?? asset.uri.split("/").pop() ?? "recu.jpg";

    try {
      const document = await uploadMutation.mutateAsync({
        filename,
        contentBase64: base64,
      });
      // Auto-scan images right after upload (JPEG/PNG only).
      if (IMAGE_TYPES.has(document.contentType)) {
        const scanResult = await scanMutation.mutateAsync(document.id);
        setScans((current) => ({ ...current, [document.id]: scanResult }));
      }
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const scan = async (documentId: string) => {
    setActionError(null);
    try {
      const result = await scanMutation.mutateAsync(documentId);
      setScans((current) => ({ ...current, [documentId]: result }));
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const attach = async (documentId: string, transactionId: string) => {
    setActionError(null);
    setLinkDone(null);
    try {
      await attachMutation.mutateAsync({ documentId, transactionId });
      setLinkDone(t("receipts.linkDone"));
      setScans((current) => {
        const next = { ...current };
        delete next[documentId];
        return next;
      });
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const createDraft = async (documentId: string) => {
    setActionError(null);
    setLinkDone(null);
    try {
      await createDraftMutation.mutateAsync(documentId);
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const confirmDraft = async (document: DocumentItem) => {
    const draft = document.draft;
    if (draft === null) return;
    setActionError(null);
    setLinkDone(null);
    const payload: { date?: string } = {};
    if (draft.date === null) {
      const typed = (draftDates[document.id] ?? "").trim();
      if (typed === "") {
        setActionError(t("receipts.draftDateRequired"));
        return;
      }
      payload.date = typed;
    }
    try {
      await confirmDraftMutation.mutateAsync({ documentId: document.id, payload });
      setLinkDone(t("receipts.draftConfirmed"));
      setScans((current) => {
        const next = { ...current };
        delete next[document.id];
        return next;
      });
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const discardDraft = async (documentId: string) => {
    setActionError(null);
    setLinkDone(null);
    try {
      await discardDraftMutation.mutateAsync(documentId);
      setLinkDone(t("receipts.draftDiscarded"));
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const addTag = async (documentId: string) => {
    const tag = (tagDrafts[documentId] ?? "").trim();
    if (tag === "") return;
    setActionError(null);
    setLinkDone(null);
    try {
      await addTagMutation.mutateAsync({ id: documentId, tag });
      setTagDrafts((current) => ({ ...current, [documentId]: "" }));
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const removeTag = async (documentId: string, tag: string) => {
    setActionError(null);
    setLinkDone(null);
    try {
      await removeTagMutation.mutateAsync({ id: documentId, tag });
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const toggleRetention = async (document: DocumentItem) => {
    setActionError(null);
    try {
      await retentionMutation.mutateAsync({ id: document.id, retention: !document.retention });
    } catch (error) {
      setActionError(mapApiErrorToFrench(error));
    }
  };

  const statusColor = (status: ReceiptScan["status"]) =>
    status === "parsed" ? colors.success : status === "partial" ? colors.warning : colors.danger;

  const renderDraftCard = (document: DocumentItem) => {
    const draft = document.draft;
    if (draft === null || draft.status !== "pending") return null;
    return (
      <View style={styles.scanCard}>
        <Text style={[styles.scanSection, { color: colors.primary }]}>
          {t("receipts.draftSection")}
        </Text>
        <Text style={[styles.scanField, { color: colors.text }]}>
          {formatTnd(draft.amount)}
          {draft.date !== null ? ` · ${formatDateFr(draft.date)}` : ""}
        </Text>
        {draft.note !== null ? (
          <Text style={[styles.scanMeta, { color: colors.textMuted }]}>{draft.note}</Text>
        ) : null}
        {draft.date === null ? (
          <TextInput
            style={[styles.dateInput, { color: colors.text, borderColor: colors.primary }]}
            value={draftDates[document.id] ?? ""}
            onChangeText={(text) =>
              setDraftDates((current) => ({ ...current, [document.id]: text }))
            }
            placeholder={t("receipts.draftDateHint")}
            placeholderTextColor={colors.textMuted}
            accessibilityLabel={t("receipts.draftDateHint")}
            autoCapitalize="none"
          />
        ) : null}
        <View style={styles.draftActions}>
          <Button
            title={
              confirmDraftMutation.isPending &&
              confirmDraftMutation.variables?.documentId === document.id
                ? t("receipts.draftConfirmPending")
                : t("receipts.draftConfirm")
            }
            onPress={() => void confirmDraft(document)}
            loading={
              confirmDraftMutation.isPending &&
              confirmDraftMutation.variables?.documentId === document.id
            }
          />
          <Button
            title={
              discardDraftMutation.isPending && discardDraftMutation.variables === document.id
                ? t("receipts.draftDiscardPending")
                : t("receipts.draftDiscard")
            }
            onPress={() => void discardDraft(document.id)}
            loading={
              discardDraftMutation.isPending && discardDraftMutation.variables === document.id
            }
            variant="secondary"
          />
        </View>
      </View>
    );
  };

  const renderScanCard = (document: DocumentItem) => {
    const scanResult = scans[document.id];
    if (scanResult === undefined) return null;
    const canDraft =
      scanResult.amount !== null &&
      document.transactionId === null &&
      document.draft?.status !== "pending";
    return (
      <View style={styles.scanCard}>
        <View style={styles.scanHeader}>
          <Text style={[styles.scanBadge, { color: statusColor(scanResult.status) }]}>
            {t(STATUS_LABEL[scanResult.status])}
          </Text>
          <Text style={[styles.scanMeta, { color: colors.textMuted }]}>
            {formatDateFr(scanResult.scannedAt)}
          </Text>
        </View>
        <Text style={[styles.scanField, { color: colors.text }]}>
          {scanResult.merchant !== null
            ? t("receipts.merchant").replace("{merchant}", scanResult.merchant)
            : t("receipts.noMerchant")}
        </Text>
        <Text style={[styles.scanField, { color: colors.text }]}>
          {scanResult.amount !== null ? formatTnd(scanResult.amount) : t("receipts.noAmount")}
          {scanResult.date !== null ? ` · ${formatDateFr(scanResult.date)}` : ""}
        </Text>
        {scanResult.vat !== null ? (
          <Text style={[styles.scanMeta, { color: colors.textMuted }]}>
            {scanResult.vatRate !== null
              ? t("receipts.vatWithRate")
                  .replace("{rate}", String(scanResult.vatRate))
                  .replace("{amount}", formatTnd(scanResult.vat))
              : t("receipts.vat").replace("{amount}", formatTnd(scanResult.vat))}
          </Text>
        ) : null}
        <Text style={[styles.scanMeta, { color: colors.textMuted }]}>
          {t("receipts.confidence").replace("{value}", String(scanResult.confidence))}
        </Text>

        <Text style={[styles.scanSection, { color: colors.primary }]}>
          {t("receipts.matchesSection")}
        </Text>
        {scanResult.matches.length === 0 ? (
          <Text style={[styles.scanMeta, { color: colors.textMuted }]}>
            {t("receipts.noMatches")}
          </Text>
        ) : (
          scanResult.matches.map((match) => (
            <View key={match.id} style={styles.matchRow}>
              <View style={styles.matchInfo}>
                <Text style={[styles.matchTitle, { color: colors.text }]}>
                  {match.category !== null ? match.category.name : "—"}
                </Text>
                <Text style={[styles.scanMeta, { color: colors.textMuted }]}>
                  {formatDateFr(match.date)} · {formatTnd(match.amount)}
                </Text>
              </View>
              <Button
                title={`${t("receipts.link")} · ${formatTnd(match.amount)}`}
                onPress={() => void attach(document.id, match.id)}
                loading={
                  attachMutation.isPending && attachMutation.variables?.transactionId === match.id
                }
                variant="secondary"
              />
            </View>
          ))
        )}
        {canDraft ? (
          <Button
            title={t("receipts.createDraft")}
            onPress={() => void createDraft(document.id)}
            loading={createDraftMutation.isPending && createDraftMutation.variables === document.id}
            variant="secondary"
          />
        ) : null}
      </View>
    );
  };

  const renderTagsCard = (document: DocumentItem) => (
    <View style={styles.scanCard}>
      <View style={styles.tagsRow}>
        <Pressable
          onPress={() => void toggleRetention(document)}
          accessibilityRole="switch"
          accessibilityState={{ checked: document.retention }}
          accessibilityLabel={t("receipts.retentionLabel")}
          style={[
            styles.chip,
            {
              backgroundColor: document.retention ? colors.primary : colors.surface,
              borderColor: document.retention ? colors.primary : colors.border,
            },
          ]}
        >
          <Text
            style={{ color: document.retention ? colors.onPrimary : colors.text, fontSize: 13 }}
          >
            {t("receipts.retentionLabel")}
          </Text>
        </Pressable>
        {document.tags.map((tag) => (
          <Pressable
            key={tag}
            onPress={() => void removeTag(document.id, tag)}
            accessibilityRole="button"
            accessibilityLabel={t("receipts.tagRemove").replace("{tag}", tag)}
            style={[styles.chip, { backgroundColor: colors.surface, borderColor: colors.border }]}
          >
            <Text style={{ color: colors.text, fontSize: 13 }}>{`#${tag} ✕`}</Text>
          </Pressable>
        ))}
      </View>
      <View style={styles.tagAddRow}>
        <TextInput
          style={[styles.tagInput, { color: colors.text, borderColor: colors.border }]}
          value={tagDrafts[document.id] ?? ""}
          onChangeText={(text) => setTagDrafts((current) => ({ ...current, [document.id]: text }))}
          placeholder={t("receipts.tagAddHint")}
          placeholderTextColor={colors.textMuted}
          accessibilityLabel={t("receipts.tagAddHint")}
          returnKeyType="done"
          onSubmitEditing={() => void addTag(document.id)}
          autoCapitalize="none"
        />
        <Button
          title={t("receipts.tagAdd")}
          onPress={() => void addTag(document.id)}
          loading={
            addTagMutation.isPending &&
            addTagMutation.variables?.id === document.id &&
            (tagDrafts[document.id] ?? "").trim() !== ""
          }
          variant="secondary"
        />
      </View>
    </View>
  );

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("receipts.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("receipts.subtitle")}</Text>

      <Button
        title={t("receipts.add")}
        onPress={() => void addReceipt()}
        loading={uploadMutation.isPending || scanMutation.isPending}
      />
      <Text style={[styles.hint, { color: colors.textMuted }]}>{t("receipts.pdfHint")}</Text>
      <ErrorBanner message={actionError} />
      {linkDone !== null ? (
        <Text style={[styles.success, { color: colors.success }]}>{linkDone}</Text>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>{t("receipts.listSection")}</Text>
      <View style={styles.searchRow}>
        <TextInput
          style={[styles.searchInput, { color: colors.text, borderColor: colors.border }]}
          value={searchDraft}
          onChangeText={setSearchDraft}
          placeholder={t("receipts.searchHint")}
          placeholderTextColor={colors.textMuted}
          accessibilityLabel={t("receipts.searchHint")}
          returnKeyType="search"
          onSubmitEditing={() => setSearch(searchDraft.trim())}
          autoCapitalize="none"
        />
        <Button
          title={t("receipts.searchButton")}
          onPress={() => setSearch(searchDraft.trim())}
          variant="secondary"
        />
      </View>
      {search !== "" ? (
        <Pressable
          onPress={() => {
            setSearch("");
            setSearchDraft("");
          }}
          accessibilityRole="button"
          accessibilityLabel={t("receipts.clearSearch").replace("{q}", search)}
        >
          <Text style={{ color: colors.primary, fontSize: 13 }}>
            {t("receipts.clearSearch").replace("{q}", search)}
          </Text>
        </Pressable>
      ) : null}
      <View style={styles.filters}>
        <Pressable
          onPress={() => setRetentionOnly(!retentionOnly)}
          accessibilityRole="button"
          accessibilityState={{ selected: retentionOnly }}
          accessibilityLabel={t("receipts.filterRetention")}
          style={[
            styles.chip,
            {
              backgroundColor: retentionOnly ? colors.primary : colors.surface,
              borderColor: retentionOnly ? colors.primary : colors.border,
            },
          ]}
        >
          <Text style={{ color: retentionOnly ? colors.onPrimary : colors.text, fontSize: 13 }}>
            {t("receipts.filterRetention")}
          </Text>
        </Pressable>
        {visibleTags.map((tag) => {
          const active = tagFilter.includes(tag);
          return (
            <Pressable
              key={tag}
              onPress={() =>
                setTagFilter((current) =>
                  current.includes(tag)
                    ? current.filter((item) => item !== tag)
                    : [...current, tag],
                )
              }
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              accessibilityLabel={t("receipts.tagFilter").replace("{tag}", tag)}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? colors.primary : colors.surface,
                  borderColor: active ? colors.primary : colors.border,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 13 }}>
                {`#${tag}`}
              </Text>
            </Pressable>
          );
        })}
      </View>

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
      ) : documents.length === 0 ? (
        <View style={styles.center}>
          <Text style={[styles.emptyTitle, { color: colors.text }]}>
            {t("receipts.emptyTitle")}
          </Text>
          <Text style={[styles.emptyHint, { color: colors.textMuted }]}>
            {t("receipts.emptyHint")}
          </Text>
        </View>
      ) : (
        <FlatList
          data={documents}
          keyExtractor={(item) => item.id}
          scrollEnabled={false}
          renderItem={({ item }) => (
            <View style={[styles.card, { backgroundColor: colors.surface }]}>
              <View style={styles.cardHeader}>
                <Text style={[styles.cardTitle, { color: colors.text }]} numberOfLines={1}>
                  {item.filename}
                </Text>
                {item.transactionId !== null ? (
                  <Text style={[styles.badge, { color: colors.success }]}>
                    {t("receipts.linked")}
                  </Text>
                ) : IMAGE_TYPES.has(item.contentType) ? (
                  <Pressable
                    onPress={() => void scan(item.id)}
                    accessibilityRole="button"
                    accessibilityLabel={t("receipts.scan")}
                    disabled={scanMutation.isPending}
                    style={styles.scanButton}
                  >
                    <Text style={[styles.scanAction, { color: colors.primary }]}>
                      {scanMutation.isPending && scanMutation.variables === item.id
                        ? t("receipts.scanPending")
                        : t("receipts.scan")}
                    </Text>
                  </Pressable>
                ) : null}
              </View>
              <Text style={[styles.cardMeta, { color: colors.textMuted }]}>
                {item.contentType} · {formatDateFr(item.uploadedAt)}
              </Text>
              {renderTagsCard(item)}
              {renderDraftCard(item)}
              {renderScanCard(item)}
              <Button
                title={t("common.delete")}
                onPress={() => void deleteMutation.mutateAsync(item.id).catch(() => undefined)}
                variant="danger"
              />
            </View>
          )}
          ListFooterComponent={
            hasNextPage ? (
              <Button
                title={query.isFetchingNextPage ? t("common.loading") : t("receipts.loadMore")}
                onPress={() => void query.fetchNextPage()}
                variant="secondary"
                disabled={query.isFetchingNextPage}
              />
            ) : undefined
          }
        />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8 },
  subtitle: { fontSize: 14 },
  hint: { fontSize: 12 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  searchRow: { flexDirection: "row", gap: 8, alignItems: "center" },
  searchInput: {
    flex: 1,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 14,
  },
  filters: { flexDirection: "row", gap: 8, flexWrap: "wrap" },
  chip: { borderRadius: 999, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 6 },
  center: { alignItems: "center", paddingVertical: 32, gap: 8 },
  emptyTitle: { fontSize: 17, fontWeight: "600" },
  emptyHint: { fontSize: 14 },
  success: { fontSize: 13, fontWeight: "600" },
  card: { borderRadius: 12, padding: 14, gap: 8 },
  cardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 8,
    alignItems: "center",
  },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: "600" },
  badge: { fontSize: 13, fontWeight: "700" },
  cardMeta: { fontSize: 12 },
  scanButton: { paddingVertical: 4, paddingHorizontal: 8 },
  scanAction: { fontSize: 13, fontWeight: "700" },
  scanCard: {
    gap: 6,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: "#94A3B8",
    paddingTop: 8,
  },
  scanHeader: { flexDirection: "row", justifyContent: "space-between" },
  scanBadge: { fontSize: 13, fontWeight: "700" },
  scanMeta: { fontSize: 12 },
  scanField: { fontSize: 14, fontWeight: "600" },
  scanSection: { fontSize: 12, fontWeight: "700", textTransform: "uppercase", marginTop: 4 },
  matchRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  matchInfo: { flex: 1, gap: 2 },
  matchTitle: { fontSize: 14, fontWeight: "600" },
  dateInput: {
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 14,
  },
  draftActions: { flexDirection: "row", gap: 8, marginTop: 4 },
  tagsRow: { flexDirection: "row", gap: 6, flexWrap: "wrap", alignItems: "center" },
  tagAddRow: { flexDirection: "row", gap: 8, alignItems: "center" },
  tagInput: {
    flex: 1,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 14,
  },
});
