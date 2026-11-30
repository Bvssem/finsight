/** Registration screen (French UI) with client-side zod validation. */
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
import type { RegisterNavigationProp } from "../../navigation/types";
import { useTheme } from "../../theme/ThemeProvider";
import { useAuthStore } from "../../stores/authStore";

const registerSchema = z
  .object({
    fullName: z.string().min(2, { error: t("auth.validation.fullNameRequired") }),
    email: z.email({ error: t("auth.validation.emailInvalid") }),
    password: z.string().min(12, { error: t("auth.validation.passwordTooShort") }),
    confirmPassword: z.string().min(1, { error: t("auth.validation.passwordRequired") }),
  })
  .refine((values) => values.password === values.confirmPassword, {
    path: ["confirmPassword"],
    error: t("auth.validation.passwordMismatch"),
  });

type RegisterFormValues = z.infer<typeof registerSchema>;

export function RegisterScreen({ navigation }: { navigation: RegisterNavigationProp }) {
  const { colors } = useTheme();
  const register = useAuthStore((state) => state.register);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { fullName: "", email: "", password: "", confirmPassword: "" },
  });

  const onSubmit = handleSubmit(async (values: RegisterFormValues) => {
    setServerError(null);
    try {
      await register(values.fullName, values.email, values.password);
    } catch (error: unknown) {
      setServerError(mapApiErrorToFrench(error));
    }
  });

  return (
    <Screen scroll>
      <Text style={[styles.title, { color: colors.text }]}>{t("auth.register.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>
        {t("auth.register.subtitle")}
      </Text>

      <View style={styles.form}>
        <ErrorBanner message={serverError} />
        <Controller
          control={control}
          name="fullName"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("auth.register.fullNameLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              autoCapitalize="words"
              autoComplete="name"
            />
          )}
        />
        <Controller
          control={control}
          name="email"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("auth.register.emailLabel")}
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
              label={t("auth.register.passwordLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              secureTextEntry
              autoCapitalize="none"
              autoComplete="new-password"
            />
          )}
        />
        <Text style={[styles.hint, { color: colors.textMuted }]}>
          {t("auth.register.passwordHint")}
        </Text>
        <Controller
          control={control}
          name="confirmPassword"
          render={({ field: { onChange, onBlur, value }, fieldState: { error } }) => (
            <TextField
              label={t("auth.register.confirmLabel")}
              value={value}
              onChangeText={onChange}
              onBlur={onBlur}
              error={error?.message}
              secureTextEntry
              autoCapitalize="none"
              autoComplete="new-password"
            />
          )}
        />
        <View style={styles.spacer} />
        <Button
          title={t("auth.register.submit")}
          onPress={() => void onSubmit()}
          loading={isSubmitting}
        />
      </View>

      <View style={styles.footer}>
        <Text style={[styles.footerText, { color: colors.textMuted }]}>
          {t("auth.register.hasAccount")}
        </Text>
        <TouchableOpacity
          onPress={() => navigation.navigate("Login")}
          accessibilityRole="link"
          accessibilityLabel={t("auth.register.goLogin")}
        >
          <Text style={[styles.link, { color: colors.primary }]}>{t("auth.register.goLogin")}</Text>
        </TouchableOpacity>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 28, fontWeight: "700", marginTop: 32 },
  subtitle: { fontSize: 15, marginTop: 6, marginBottom: 20 },
  form: { gap: 4 },
  hint: { fontSize: 12, marginTop: 4, marginBottom: 4 },
  spacer: { height: 12 },
  footer: { flexDirection: "row", gap: 8, marginTop: 24, justifyContent: "center" },
  footerText: { fontSize: 14 },
  link: { fontSize: 14, fontWeight: "600" },
});
