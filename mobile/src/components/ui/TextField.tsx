/** Labeled text input with validation error display. */
import { StyleSheet, Text, TextInput, type TextInputProps } from "react-native";
import { useTheme } from "../../theme/ThemeProvider";

interface TextFieldProps extends TextInputProps {
  label: string;
  error?: string;
}

export function TextField({ label, error, style, ...inputProps }: TextFieldProps) {
  const { colors } = useTheme();
  return (
    <>
      <Text style={[styles.label, { color: colors.text }]}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.textMuted}
        style={[
          styles.input,
          {
            color: colors.text,
            backgroundColor: colors.inputBackground,
            borderColor: error !== undefined ? colors.danger : colors.border,
          },
          style,
        ]}
        {...inputProps}
      />
      {error !== undefined && error.length > 0 && (
        <Text style={[styles.error, { color: colors.danger }]} accessibilityRole="alert">
          {error}
        </Text>
      )}
    </>
  );
}

const styles = StyleSheet.create({
  label: { fontSize: 14, fontWeight: "600", marginBottom: 6 },
  input: {
    borderWidth: 1,
    borderRadius: 10,
    minHeight: 48,
    paddingHorizontal: 12,
    fontSize: 16,
  },
  error: { fontSize: 13, marginTop: 4, marginBottom: 4 },
});
