/**
 * Branch & ATM map (Phase 5): the locator's results drawn on a map.
 *
 * The map itself is an inline-HTML slippy map inside react-native-webview
 * (see branchMapHtml.ts — no new dependencies); the branch list comes from
 * the same cached `useBranches` query as the list screen, so pins stay
 * visible offline even though map tiles need network. Tapping a pin sends
 * a postMessage that selects the branch and shows its detail card with the
 * usual open-in-maps action.
 */
import { useMemo, useState } from "react";
import * as Location from "expo-location";
import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView, type WebViewMessageEvent } from "react-native-webview";
import { branchMapsUrl } from "../../api/branches";
import type { Branch } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { StaleDataBanner } from "../../components/ui/StaleDataBanner";
import { useBranches } from "../../hooks/useBranches";
import { t } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";
import { branchMapHtml, type MapPin } from "./branchMapHtml";

type BranchTypeFilter = "all" | "branch" | "atm";

/** Fallback map centre (Tunis) used before the user shares a position. */
const DEFAULT_CENTER = { lat: 36.8065, lng: 10.1815 };

export function BranchMapScreen() {
  const { colors } = useTheme();
  const [position, setPosition] = useState<{ lat: number; lng: number } | null>(null);
  const [permissionError, setPermissionError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<BranchTypeFilter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  async function locate() {
    setPermissionError(null);
    const permission = await Location.requestForegroundPermissionsAsync();
    if (!permission.granted) {
      setPermissionError(t("branches.permissionDenied"));
      return;
    }
    const location = await Location.getCurrentPositionAsync({});
    setPosition({ lat: location.coords.latitude, lng: location.coords.longitude });
  }

  const branchesQuery = useBranches(
    {
      lat: position?.lat ?? 0,
      lng: position?.lng ?? 0,
      radiusKm: 100,
      ...(typeFilter !== "all" ? { type: typeFilter } : {}),
    },
    position !== null,
  );
  const items = branchesQuery.data?.items;
  const branches = useMemo(() => items ?? [], [items]);
  const selected =
    selectedId === null ? null : (branches.find((branch) => branch.id === selectedId) ?? null);

  const html = useMemo(() => {
    const pins: MapPin[] = branches.map((branch) => ({
      id: branch.id,
      lat: branch.lat,
      lng: branch.lng,
      color: branch.type === "branch" ? colors.primary : colors.success,
    }));
    return branchMapHtml(pins, position ?? DEFAULT_CENTER);
  }, [branches, colors.primary, colors.success, position]);

  function onMessage(event: WebViewMessageEvent) {
    try {
      const message = JSON.parse(event.nativeEvent.data) as { type?: string; id?: string };
      if (message.type === "select" && typeof message.id === "string") {
        setSelectedId(message.id);
      }
    } catch {
      // Ignore malformed messages from the map document.
    }
  }

  return (
    <Screen>
      <Text style={{ color: colors.textMuted, marginBottom: 12 }}>{t("branches.demoNotice")}</Text>

      <Button title={t("branches.locate")} onPress={() => void locate()} />

      {permissionError !== null ? <ErrorBanner message={permissionError} /> : null}

      <View style={styles.row}>
        {(["all", "branch", "atm"] as const).map((candidate) => (
          <Pressable
            key={candidate}
            accessibilityRole="button"
            onPress={() => {
              setTypeFilter(candidate);
              setSelectedId(null);
            }}
            style={[
              styles.chip,
              { backgroundColor: typeFilter === candidate ? colors.primary : colors.surface },
            ]}
          >
            <Text
              style={{
                color: typeFilter === candidate ? colors.onPrimary : colors.text,
                fontSize: 13,
              }}
            >
              {t(`branches.filter.${candidate}`)}
            </Text>
          </Pressable>
        ))}
      </View>

      <StaleDataBanner cachedAt={branchesQuery.cachedAt} />
      {branchesQuery.isStale ? (
        <Text style={{ color: colors.textMuted, marginBottom: 8 }}>
          {t("branches.map.offlineTiles")}
        </Text>
      ) : null}

      <View style={[styles.mapCard, { backgroundColor: colors.surface }]}>
        {position === null ? (
          <View style={styles.placeholder}>
            <Text style={{ color: colors.textMuted, textAlign: "center" }}>
              {t("branches.needLocation")}
            </Text>
          </View>
        ) : branchesQuery.isPending ? (
          <View style={styles.placeholder}>
            <ActivityIndicator color={colors.primary} />
          </View>
        ) : (
          <WebView
            source={{ html }}
            originWhitelist={["*"]}
            javaScriptEnabled
            onMessage={onMessage}
            style={styles.webview}
            testID="branch-map-webview"
          />
        )}
      </View>

      <Text style={{ color: colors.textMuted, marginTop: 8, marginBottom: 4 }}>
        {t("branches.map.hint")}
      </Text>

      {branchesQuery.isError ? <ErrorBanner message={t("branches.loadError")} /> : null}

      {selected !== null ? <BranchCard branch={selected} /> : null}
    </Screen>
  );
}

function BranchCard({ branch }: { branch: Branch }) {
  const { colors } = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      onPress={() => void Linking.openURL(branchMapsUrl(branch))}
      style={[styles.card, { backgroundColor: colors.surface }]}
    >
      <View style={styles.row}>
        <Text style={[styles.cardTitle, { color: colors.text, flex: 1 }]}>{branch.name}</Text>
        <Text style={{ color: colors.primary, fontWeight: "600" }}>
          {`${branch.distanceKm.toFixed(1)} km`}
        </Text>
      </View>
      <Text style={{ color: colors.textMuted }}>
        {branch.address}, {branch.city} · {t(`branches.filter.${branch.type}`)}
      </Text>
      <Text style={{ color: colors.primary, marginTop: 4 }}>{t("branches.openInMaps")}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 8, marginVertical: 8 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "transparent",
  },
  mapCard: { borderRadius: 12, overflow: "hidden", height: 360 },
  webview: { flex: 1, backgroundColor: "transparent" },
  placeholder: { flex: 1, alignItems: "center", justifyContent: "center" },
  card: { borderRadius: 12, padding: 12, marginTop: 8 },
  cardTitle: { fontSize: 15, fontWeight: "600", marginBottom: 2 },
});
