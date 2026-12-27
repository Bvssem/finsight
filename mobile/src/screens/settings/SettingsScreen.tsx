/**
 * Settings screen (French UI): profile rename, password change with session
 * rotation, theme mode (system / light / dark), data tools (imports, bank,
 * receipts, reports) and session actions.
 */
import { useState } from "react";
import { Pressable, Share, StyleSheet, Text, View } from "react-native";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import {
  useChangePassword,
  useDeleteMyAccount,
  useExportMyData,
  useUpdateProfile,
} from "../../hooks/useUsers";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import { useTheme, type ThemeMode } from "../../theme/ThemeProvider";
import { useAuthStore } from "../../stores/authStore";
import type { SettingsNavigationProp } from "../../navigation/types";

const THEME_MODES: ThemeMode[] = ["system", "light", "dark"];

/** French labels for the main export sections (Phase 2). */
const EXPORT_SECTION_LABELS: Record<string, string> = {
  transactions: "Transactions",
  budgets: "Budgets",
  categories: "Catégories",
  accounts: "Comptes",
  entities: "Entités",
  documents: "Documents",
  imports: "Imports",
  assets: "Actifs",
  journal_entries: "Écritures",
  notifications: "Notifications",
};

const THEME_LABELS: Record<ThemeMode, string> = {
  system: t("settings.theme.system"),
  light: t("settings.theme.light"),
  dark: t("settings.theme.dark"),
};

export function SettingsScreen({ navigation }: { navigation?: SettingsNavigationProp }) {
  const { colors, mode, setMode } = useTheme();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const logoutAllDevices = useAuthStore((state) => state.logoutAllDevices);

  const [fullName, setFullName] = useState(user?.fullName ?? "");
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileSaved, setProfileSaved] = useState(false);
  const profileMutation = useUpdateProfile();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [passwordSaved, setPasswordSaved] = useState(false);
  const passwordMutation = useChangePassword();

  const [logoutError, setLogoutError] = useState<string | null>(null);

  const exportMutation = useExportMyData();
  const [exportError, setExportError] = useState<string | null>(null);

  const deleteMutation = useDeleteMyAccount();
  const [deletePassword, setDeletePassword] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const saveProfile = async () => {
    setProfileError(null);
    setProfileSaved(false);
    const trimmed = fullName.trim();
    if (trimmed === "") {
      setProfileError(t("entities.validation.nameRequired"));
      return;
    }
    try {
      await profileMutation.mutateAsync(trimmed);
      setProfileSaved(true);
    } catch {
      setProfileError(mapApiErrorToFrench(profileMutation.error));
    }
  };

  const savePassword = async () => {
    setPasswordError(null);
    setPasswordSaved(false);
    if (currentPassword === "") {
      setPasswordError(t("settings.validation.currentRequired"));
      return;
    }
    if (newPassword.length < 12) {
      setPasswordError(t("settings.validation.newTooShort"));
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError(t("settings.validation.mismatch"));
      return;
    }
    try {
      await passwordMutation.mutateAsync({ current: currentPassword, next: newPassword });
      setPasswordSaved(true);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch {
      setPasswordError(mapApiErrorToFrench(passwordMutation.error));
    }
  };

  const handleLogout = async () => {
    setLogoutError(null);
    try {
      await logout();
    } catch {
      setLogoutError(t("errors.default"));
    }
  };

  const handleLogoutAll = async () => {
    setLogoutError(null);
    try {
      await logoutAllDevices();
    } catch {
      setLogoutError(t("errors.default"));
    }
  };

  const runExport = async () => {
    setExportError(null);
    try {
      await exportMutation.mutateAsync();
    } catch (error) {
      setExportError(mapApiErrorToFrench(error));
    }
  };

  const shareExport = async () => {
    if (exportMutation.data === undefined) return;
    try {
      await Share.share({
        message: exportMutation.data.raw,
        title: "FinSight — export de mes données",
      });
    } catch {
      // The user dismissed the share sheet; nothing to report.
    }
  };

  const startDelete = () => {
    if (deletePassword === "") {
      setDeleteError(t("settings.validation.deletePasswordRequired"));
      return;
    }
    setDeleteError(null);
    setConfirmDelete(true);
  };

  const confirmDeleteAccount = async () => {
    setDeleteError(null);
    try {
      await deleteMutation.mutateAsync(deletePassword);
      // On success the hook clears the session; the navigator switches to
      // the login stack and this screen unmounts.
    } catch (error) {
      setConfirmDelete(false);
      setDeleteError(mapApiErrorToFrench(error));
    }
  };

  return (
    <Screen scroll style={styles.screen}>
      <Text style={[styles.title, { color: colors.text }]}>{t("settings.title")}</Text>

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("settings.profileSection")}
      </Text>
      <TextField
        label={t("settings.fullNameLabel")}
        value={fullName}
        onChangeText={(value) => {
          setFullName(value);
          setProfileSaved(false);
        }}
        autoCapitalize="words"
      />
      <TextField
        label={t("settings.emailLabel")}
        value={user?.email ?? ""}
        onChangeText={() => {
          // Email is immutable; field is display-only.
        }}
        editable={false}
      />
      <Button
        title={t("settings.saveProfile")}
        onPress={() => void saveProfile()}
        loading={profileMutation.isPending}
        variant="secondary"
      />
      <ErrorBanner message={profileError} />
      {profileSaved ? (
        <Text style={[styles.success, { color: colors.success }]}>
          {t("settings.profileSaved")}
        </Text>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("settings.securitySection")}
      </Text>
      <TextField
        label={t("settings.currentPasswordLabel")}
        value={currentPassword}
        onChangeText={(value) => {
          setCurrentPassword(value);
          setPasswordSaved(false);
        }}
        secureTextEntry
        autoCapitalize="none"
      />
      <TextField
        label={t("settings.newPasswordLabel")}
        value={newPassword}
        onChangeText={(value) => {
          setNewPassword(value);
          setPasswordSaved(false);
        }}
        secureTextEntry
        autoCapitalize="none"
      />
      <TextField
        label={t("settings.confirmPasswordLabel")}
        value={confirmPassword}
        onChangeText={setConfirmPassword}
        secureTextEntry
        autoCapitalize="none"
      />
      <Button
        title={t("settings.changePassword")}
        onPress={() => void savePassword()}
        loading={passwordMutation.isPending}
        variant="secondary"
      />
      <ErrorBanner message={passwordError} />
      {passwordSaved ? (
        <Text style={[styles.success, { color: colors.success }]}>
          {t("settings.passwordChanged")}
        </Text>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("settings.appearanceSection")}
      </Text>
      <Text style={[styles.label, { color: colors.text }]}>{t("settings.themeLabel")}</Text>
      <View style={styles.themeRow} accessibilityRole="tablist">
        {THEME_MODES.map((candidate) => {
          const active = mode === candidate;
          return (
            <Pressable
              key={candidate}
              onPress={() => setMode(candidate)}
              accessibilityRole="button"
              accessibilityLabel={THEME_LABELS[candidate]}
              accessibilityState={{ selected: active }}
              style={[
                styles.themeChip,
                {
                  backgroundColor: active ? colors.primary : colors.surface,
                  borderColor: active ? colors.primary : colors.border,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onPrimary : colors.text, fontSize: 13 }}>
                {THEME_LABELS[candidate]}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <Text style={[styles.section, { color: colors.primary }]}>{t("settings.dataSection")}</Text>
      {navigation ? (
        <>
          <Button
            title={t("settings.importsLink")}
            onPress={() => navigation.navigate("Imports")}
            variant="secondary"
          />
          <Button
            title={t("settings.bankLink")}
            onPress={() => navigation.navigate("Bank")}
            variant="secondary"
          />
          <Button
            title={t("settings.receiptsLink")}
            onPress={() => navigation.navigate("Receipts")}
            variant="secondary"
          />
          <Button
            title={t("settings.reportsLink")}
            onPress={() => navigation.navigate("Reports")}
            variant="secondary"
          />
          <Button
            title={t("settings.expenseReportsLink")}
            onPress={() => navigation.navigate("ExpenseReports")}
            variant="secondary"
          />
          <Button
            title={t("settings.accountingLink")}
            onPress={() => navigation.navigate("Accounting")}
            variant="secondary"
          />
          <Button
            title={t("settings.journalLink")}
            onPress={() => navigation.navigate("Journal")}
            variant="secondary"
          />
          <Button
            title={t("settings.assetsLink")}
            onPress={() => navigation.navigate("AssetsScreen")}
            variant="secondary"
          />
          <Button
            title={t("settings.notificationsLink")}
            onPress={() => navigation.navigate("Notifications")}
            variant="secondary"
          />
          <Button
            title={t("settings.branchesLink")}
            onPress={() => navigation.navigate("Branches")}
            variant="secondary"
          />
          {user?.role === "admin" ? (
            <Button
              title={t("settings.adminLink")}
              onPress={() => navigation.navigate("Admin")}
              variant="secondary"
            />
          ) : null}
        </>
      ) : null}

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("settings.privacySection")}
      </Text>
      <Button
        title={t("settings.exportData")}
        onPress={() => void runExport()}
        loading={exportMutation.isPending}
        variant="secondary"
      />
      {exportMutation.data ? (
        <View style={[styles.card, { backgroundColor: colors.surface }]}>
          {Object.entries(EXPORT_SECTION_LABELS).map(([section, label]) => (
            <View key={section} style={styles.statRow}>
              <Text style={{ color: colors.textMuted, flex: 1 }}>{label}</Text>
              <Text style={{ color: colors.text, fontWeight: "700" }}>
                {String(exportMutation.data.counts[section] ?? 0)}
              </Text>
            </View>
          ))}
          <Button
            title={t("settings.exportShare")}
            onPress={() => void shareExport()}
            variant="secondary"
          />
        </View>
      ) : null}
      <ErrorBanner message={exportError} />

      {!deleteMutation.isSuccess ? (
        <>
          <Text style={[styles.danger, { color: colors.danger }]}>
            {t("settings.deleteAccountWarning")}
          </Text>
          <TextField
            label={t("settings.deletePasswordLabel")}
            value={deletePassword}
            onChangeText={(value) => {
              setDeletePassword(value);
              setConfirmDelete(false);
            }}
            secureTextEntry
            autoCapitalize="none"
          />
          {confirmDelete ? (
            <View style={styles.row}>
              <Button
                title={t("settings.deleteAccountConfirm")}
                onPress={() => void confirmDeleteAccount()}
                loading={deleteMutation.isPending}
                variant="danger"
              />
              <Button
                title={t("settings.deleteAccountCancel")}
                onPress={() => setConfirmDelete(false)}
                variant="secondary"
              />
            </View>
          ) : (
            <Button title={t("settings.deleteAccount")} onPress={startDelete} variant="danger" />
          )}
          <ErrorBanner message={deleteError} />
        </>
      ) : (
        <Text style={[styles.success, { color: colors.success }]}>
          {t("settings.deleteAccountDone")}
        </Text>
      )}

      <Text style={[styles.section, { color: colors.primary }]}>
        {t("settings.sessionSection")}
      </Text>
      <Button
        title={t("settings.logout")}
        onPress={() => void handleLogout()}
        variant="secondary"
      />
      <Button
        title={t("settings.logoutAll")}
        onPress={() => void handleLogoutAll()}
        variant="danger"
      />
      <ErrorBanner message={logoutError} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  screen: { gap: 10 },
  title: { fontSize: 24, fontWeight: "700", marginTop: 8, marginBottom: 8 },
  section: { fontSize: 13, fontWeight: "700", textTransform: "uppercase", marginTop: 18 },
  label: { fontSize: 14, fontWeight: "600" },
  success: { fontSize: 13, fontWeight: "600" },
  danger: { fontSize: 13, fontWeight: "600" },
  card: { borderRadius: 12, padding: 12, gap: 8 },
  statRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 2 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  themeRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 },
  themeChip: {
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
});
