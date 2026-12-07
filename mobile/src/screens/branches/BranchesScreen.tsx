/**
 * Branch & ATM locator (Sprint 8): nearest demo-bank locations around the
 * user's position (expo-location), with a type filter and open-in-maps.
 * Phase 5: a "map view" button opens the same results on a map screen.
 */
import { useState } from "react";
import * as Location from "expo-location";
import {
  ActivityIndicator,
  FlatList,
  Linking,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { branchMapsUrl } from "../../api/branches";
import type { Branch } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { useBranches } from "../../hooks/useBranches";
import { t } from "../../i18n/fr";
import type { BranchesNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";

type BranchTypeFilter = "all" | "branch" | "atm";

export function BranchesScreen({ navigation }: { navigation: BranchesNavigationProp }) {
  const { colors } = useTheme();
  const [position, setPosition] = useState<{ lat: number; lng: number } | null>(null);
  const [permissionError, setPermissionError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<BranchTypeFilter>("all");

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
  const branches = branchesQuery.data?.items ?? [];

  return (
    <Screen>
      <Text style={[styles.title, { color: colors.text }]}>{t("branches.title")}</Text>
      <Text style={{ color: colors.textMuted, marginBottom: 12 }}>{t("branches.demoNotice")}</Text>

      <Button title={t("branches.locate")} onPress={() => void locate()} />

      <Button
        title={t("branches.showMap")}
        onPress={() => navigation.navigate("BranchMap")}
        variant="secondary"
      />

      {permissionError !== null ? <ErrorBanner message={permissionError} /> : null}

      <View style={styles.row}>
        {(["all", "branch", "atm"] as const).map((candidate) => (
          <Pressable
            key={candidate}
            accessibilityRole="button"
            onPress={() => setTypeFilter(candidate)}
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

      {position === null ? (
        <Text style={{ color: colors.textMuted, marginTop: 16 }}>{t("branches.needLocation")}</Text>
      ) : branchesQuery.isPending ? (
        <ActivityIndicator color={colors.primary} />
      ) : branchesQuery.isError ? (
        <ErrorBanner message={t("branches.loadError")} />
      ) : (
        <FlatList
          data={branches}
          keyExtractor={(item) => item.id}
          ListEmptyComponent={
            <Text style={{ color: colors.textMuted, marginTop: 16 }}>{t("branches.empty")}</Text>
          }
          renderItem={({ item }) => <BranchRow branch={item} />}
        />
      )}
    </Screen>
  );
}

function BranchRow({ branch }: { branch: Branch }) {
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
  title: { fontSize: 22, fontWeight: "700", marginBottom: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, marginVertical: 8 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "transparent",
  },
  card: { borderRadius: 12, padding: 12, marginVertical: 6 },
  cardTitle: { fontSize: 15, fontWeight: "600", marginBottom: 2 },
});
