/** Login screen (French UI) with client-side zod validation. */
import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm } from "react-hook-form";
import { useState } from "react";
import { StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { z } from "zod";
import { Button } from "../../components/ui/Button";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { TextField } from "../../components/ui/TextField";
import { mapApiErrorToFrench } from "../../i18n/errors";
import { t } from "../../i18n/fr";
import type { LoginNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { useAuthStore } from "../../stores/authStore";

const loginSchema = z.object({
  email: z.email({ error: t("auth.validation.emailInvalid") }),
  password: z.string().min(1, { error: t("auth.validation.passwordRequired") }),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginScreen({ navigation }: { navigation: LoginNavigationProp }) {
  const { colors } = useTheme();
  const login = useAuthStore((state) => state.login);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = handleSubmit(async (values: LoginFormValues) => {
    setServerError(null);
    try {
      await login(values.email, values.password);
    } catch (error: unknown) {
      setServerError(mapApiErrorToFrench(error));
    }
  });

  return (
    <Screen scroll>
      <Text style={[styles.brand, { color: colors.primary }]}>FinSight</Text>
      <Text style={[styles.title, { color: colors.text }]}>{t("auth.login.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("auth.login.subtitle")}</Text>

      <View style={styles.form}>
        <ErrorBanner message={serverError} />
        <Controller
          control={control}
          name="email"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("auth.login.emailLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              autoCapitalize="none"
              autoComplete="email"
              keyboardType="email-address"
            />
          )}
        />
        <Controller
          control={control}
          name="password"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("auth.login.passwordLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              secureTextEntry
              autoCapitalize="none"
            />
          )}
        />
        <View style={styles.spacer} />
        <Button
          title={t("auth.login.submit")}
          onPress={() => void onSubmit()}
          loading={isSubmitting}
        />
      </View>

      <View style={styles.footer}>
        <Text style={[styles.footerText, { color: colors.textMuted }]}>
          {t("auth.login.noAccount")}
        </Text>
        <TouchableOpacity
          onPress={() => navigation.navigate("Register")}
          accessibilityRole="link"
          accessibilityLabel={t("auth.login.goRegister")}
        >
          <Text style={[styles.link, { color: colors.primary }]}>{t("auth.login.goRegister")}</Text>
        </TouchableOpacity>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  brand: { fontSize: 18, fontWeight: "700", marginTop: 40 },
  title: { fontSize: 30, fontWeight: "700", marginTop: 4 },
  subtitle: { fontSize: 16, marginTop: 6, marginBottom: 24 },
  form: { gap: 4 },
  spacer: { height: 12 },
  footer: { flexDirection: "row", gap: 8, marginTop: 24, justifyContent: "center" },
  footerText: { fontSize: 14 },
  link: { fontSize: 14, fontWeight: "600" },
});
