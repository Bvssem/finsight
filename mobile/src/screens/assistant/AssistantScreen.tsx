/**
 * Financial assistant chat screen (Task 8): suggested question chips,
 * a month stepper for the period questions, and the French answers with
 * the figures they were built from. No free text, no external LLM —
 * every answer is computed server-side from the user's own data.
 */
import { useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { ErrorBanner } from "../../components/ui/ErrorBanner";
import { Screen } from "../../components/ui/Screen";
import { useAssistantAsk } from "../../hooks/useAssistant";
import { t, type FrKey } from "../../i18n/fr";
import { useTheme } from "../../theme/ThemeProvider";
import type { AssistantAnswer, AssistantFigureRow, AssistantQuestionType } from "../../api/types";
import { currentMonthKey, formatDateFr, monthTitleFr, shiftMonthKey } from "../../utils/dates";
import { formatTnd } from "../../utils/money";

/** Question types that carry the stepper's month as their period. */
const PERIOD_QUESTIONS: ReadonlySet<AssistantQuestionType> = new Set([
  "total_by_category",
  "biggest_expense",
  "top_merchants",
]);

const CHIP_BY_TYPE: readonly { type: AssistantQuestionType; labelKey: FrKey }[] = [
  { type: "total_by_category", labelKey: "assistant.chips.totalByCategory" },
  { type: "biggest_expense", labelKey: "assistant.chips.biggestExpense" },
  { type: "budget_status", labelKey: "assistant.chips.budgetStatus" },
  { type: "month_over_month", labelKey: "assistant.chips.monthOverMonth" },
  { type: "top_merchants", labelKey: "assistant.chips.topMerchants" },
];

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  figures?: AssistantFigureRow[];
  isError?: boolean;
}

const STATE_LABELS: Record<string, string> = {
  ok: "à l'aise",
  warning: "attention",
  exceeded: "dépassé",
};

/** Flat label/value rows of one answer ("les chiffres utilisés"). */
export function assistantFigureRows(answer: AssistantAnswer): AssistantFigureRow[] {
  const rows: AssistantFigureRow[] = [];
  const figures = answer.figures;
  if (answer.type === "total_by_category") {
    if (figures.total !== undefined) {
      rows.push({ label: t("assistant.figures.total"), value: formatTnd(figures.total) });
    }
    for (const category of figures.categories ?? []) {
      rows.push({
        label: `${category.name} (${category.count})`,
        value: formatTnd(category.total),
      });
    }
  } else if (answer.type === "biggest_expense") {
    const transaction = figures.transaction;
    if (transaction !== undefined && transaction !== null) {
      rows.push({ label: t("assistant.figures.amount"), value: formatTnd(transaction.amount) });
      rows.push({ label: t("assistant.figures.category"), value: transaction.categoryName });
      if (transaction.note !== null) {
        rows.push({ label: t("assistant.figures.note"), value: transaction.note });
      }
      rows.push({
        label: t("assistant.figures.date"),
        value: formatDateFr(transaction.date),
      });
    }
  } else if (answer.type === "budget_status") {
    for (const budget of figures.budgets ?? []) {
      const state = STATE_LABELS[budget.state] ?? budget.state;
      rows.push({
        label: budget.name,
        value: `${formatTnd(budget.spent)} / ${formatTnd(budget.limit)} — ${state}`,
      });
    }
  } else if (answer.type === "month_over_month") {
    if (figures.currentTotal !== undefined) {
      rows.push({
        label: t("assistant.figures.currentTotal"),
        value: formatTnd(figures.currentTotal),
      });
    }
    if (figures.previousTotal !== undefined) {
      rows.push({
        label: t("assistant.figures.previousTotal"),
        value: formatTnd(figures.previousTotal),
      });
    }
    if (figures.difference !== undefined) {
      rows.push({ label: t("assistant.figures.difference"), value: formatTnd(figures.difference) });
    }
    if (figures.differencePercent !== undefined) {
      rows.push({
        label: t("assistant.figures.differencePercent"),
        value: figures.differencePercent === null ? "—" : `${figures.differencePercent} %`,
      });
    }
  } else if (answer.type === "top_merchants") {
    for (const merchant of figures.merchants ?? []) {
      rows.push({
        label: `${merchant.label} (${merchant.count})`,
        value: formatTnd(merchant.total),
      });
    }
  }
  return rows;
}

export function AssistantScreen() {
  const { colors } = useTheme();
  const [selectedMonth, setSelectedMonth] = useState(currentMonthKey());
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const ask = useAssistantAsk();
  const nextId = useRef(0);

  const askQuestion = (type: AssistantQuestionType) => {
    if (ask.isPending) {
      return;
    }
    const chip = CHIP_BY_TYPE.find((entry) => entry.type === type);
    const label = chip === undefined ? type : t(chip.labelKey);
    const withPeriod = PERIOD_QUESTIONS.has(type);
    const questionText = withPeriod ? `${label} — ${monthTitleFr(selectedMonth)}` : label;
    nextId.current += 1;
    const userMessage: ChatMessage = {
      id: `m-${nextId.current}`,
      role: "user",
      text: questionText,
    };
    setChatMessages((current) => [...current, userMessage]);

    ask.mutate(
      { type, ...(withPeriod ? { period: selectedMonth } : {}) },
      {
        onSuccess: (answer) => {
          nextId.current += 1;
          setChatMessages((current) => [
            ...current,
            {
              id: `m-${nextId.current}`,
              role: "assistant",
              text: answer.answer,
              figures: assistantFigureRows(answer),
            },
          ]);
        },
        onError: () => {
          nextId.current += 1;
          setChatMessages((current) => [
            ...current,
            {
              id: `m-${nextId.current}`,
              role: "assistant",
              text: t("assistant.error"),
              isError: true,
            },
          ]);
        },
      },
    );
  };

  return (
    <Screen scroll>
      <Text style={[styles.title, { color: colors.text }]}>{t("assistant.title")}</Text>
      <Text style={[styles.subtitle, { color: colors.textMuted }]}>{t("assistant.subtitle")}</Text>

      {/* Month stepper: the period of the three period questions. */}
      <View style={[styles.stepper, { borderColor: colors.border }]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t("assistant.prevMonth")}
          onPress={() => setSelectedMonth((value) => shiftMonthKey(value, -1))}
          style={[styles.stepButton, { backgroundColor: colors.surface }]}
        >
          <Text style={{ color: colors.text }}>‹</Text>
        </Pressable>
        <Text style={[styles.monthLabel, { color: colors.text }]}>
          {monthTitleFr(selectedMonth)}
        </Text>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t("assistant.nextMonth")}
          onPress={() => setSelectedMonth((value) => shiftMonthKey(value, 1))}
          style={[styles.stepButton, { backgroundColor: colors.surface }]}
        >
          <Text style={{ color: colors.text }}>›</Text>
        </Pressable>
      </View>

      {/* Suggested question chips. */}
      <View style={styles.chips}>
        {CHIP_BY_TYPE.map(({ type, labelKey }) => (
          <Pressable
            key={type}
            accessibilityRole="button"
            accessibilityLabel={t(labelKey)}
            onPress={() => askQuestion(type)}
            style={[styles.chip, { backgroundColor: colors.primary }]}
          >
            <Text style={[styles.chipText, { color: colors.onPrimary }]}>{t(labelKey)}</Text>
          </Pressable>
        ))}
      </View>

      {ask.isError && chatMessages.length === 0 ? (
        <ErrorBanner message={t("assistant.error")} />
      ) : null}

      {/* Conversation. */}
      {chatMessages.length === 0 && !ask.isPending ? (
        <Text style={[styles.empty, { color: colors.textMuted }]}>{t("assistant.empty")}</Text>
      ) : null}
      {chatMessages.map((message) => (
        <View
          key={message.id}
          style={[
            styles.bubble,
            { backgroundColor: colors.surface },
            message.role === "user" ? { backgroundColor: colors.primary } : null,
          ]}
        >
          {message.role === "user" ? (
            <Text style={[styles.bubbleText, { color: colors.onPrimary }]}>{message.text}</Text>
          ) : (
            <>
              <Text
                style={[
                  styles.bubbleText,
                  { color: message.isError === true ? colors.danger : colors.text },
                ]}
              >
                {message.text}
              </Text>
              {message.figures !== undefined && message.figures.length > 0 ? (
                <View style={[styles.figures, { borderColor: colors.border }]}>
                  <Text style={[styles.figuresTitle, { color: colors.textMuted }]}>
                    {t("assistant.figuresTitle")}
                  </Text>
                  {message.figures.map((row) => (
                    <View key={`${row.label}-${row.value}`} style={styles.figureRow}>
                      <Text style={[styles.figureLabel, { color: colors.textMuted }]}>
                        {row.label}
                      </Text>
                      <Text style={[styles.figureValue, { color: colors.text }]}>{row.value}</Text>
                    </View>
                  ))}
                </View>
              ) : null}
            </>
          )}
        </View>
      ))}
      {ask.isPending ? (
        <View style={[styles.bubble, { backgroundColor: colors.surface }]}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 22, fontWeight: "700", marginBottom: 4 },
  subtitle: { fontSize: 14, marginBottom: 12 },
  stepper: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
    borderWidth: 1,
    borderRadius: 12,
    paddingVertical: 6,
    marginBottom: 12,
  },
  stepButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    alignItems: "center",
    justifyContent: "center",
  },
  monthLabel: { fontSize: 15, fontWeight: "600" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 16 },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 16 },
  chipText: { fontSize: 13 },
  empty: { marginTop: 16 },
  bubble: { borderRadius: 12, padding: 12, marginVertical: 6 },
  bubbleText: { fontSize: 14 },
  figures: { marginTop: 8, borderTopWidth: 1, paddingTop: 8 },
  figuresTitle: { fontSize: 12, fontWeight: "600", marginBottom: 4 },
  figureRow: { flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 2 },
  figureLabel: { fontSize: 13, flexShrink: 1 },
  figureValue: { fontSize: 13, fontWeight: "600" },
});
