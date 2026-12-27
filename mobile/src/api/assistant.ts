/**
 * Financial assistant API calls (Task 8): one structured question at a
 * time, answered server-side by French templates over the user's own
 * analytics (no external LLM). The response always carries the figures
 * the sentence was built from.
 */
import { apiPost } from "./client";
import type {
  AssistantAnswer,
  AssistantAskRequest,
  AssistantBudgetFigure,
  AssistantCategoryFigure,
  AssistantMerchantFigure,
  AssistantQuestionType,
  AssistantTransactionFigure,
} from "./types";

interface ApiAnswerDto {
  type: AssistantQuestionType;
  period: string | null;
  answer: string;
  figures: {
    period?: string;
    total?: string;
    current_total?: string;
    previous_month?: string;
    previous_total?: string;
    difference?: string;
    difference_percent?: string | null;
    categories?: {
      category_id: string | null;
      name: string;
      total: string;
      count: number;
    }[];
    transaction?: {
      transaction_id: string;
      amount: string;
      category_id: string | null;
      category_name: string;
      note: string | null;
      date: string;
    } | null;
    budgets?: {
      budget_id: string;
      category_id: string | null;
      name: string;
      spent: string;
      limit: string;
      state: string;
    }[];
    merchants?: { label: string; total: string; count: number }[];
  };
}

function toAnswer(dto: ApiAnswerDto): AssistantAnswer {
  const categories: AssistantCategoryFigure[] | undefined = dto.figures.categories?.map((item) => ({
    categoryId: item.category_id,
    name: item.name,
    total: item.total,
    count: item.count,
  }));
  const transaction: AssistantTransactionFigure | null | undefined =
    dto.figures.transaction === undefined
      ? undefined
      : dto.figures.transaction === null
        ? null
        : {
            transactionId: dto.figures.transaction.transaction_id,
            amount: dto.figures.transaction.amount,
            categoryId: dto.figures.transaction.category_id,
            categoryName: dto.figures.transaction.category_name,
            note: dto.figures.transaction.note,
            date: dto.figures.transaction.date,
          };
  const budgets: AssistantBudgetFigure[] | undefined = dto.figures.budgets?.map((item) => ({
    budgetId: item.budget_id,
    categoryId: item.category_id,
    name: item.name,
    spent: item.spent,
    limit: item.limit,
    state: item.state,
  }));
  const merchants: AssistantMerchantFigure[] | undefined = dto.figures.merchants?.map((item) => ({
    label: item.label,
    total: item.total,
    count: item.count,
  }));
  return {
    type: dto.type,
    period: dto.period,
    answer: dto.answer,
    figures: {
      period: dto.figures.period,
      total: dto.figures.total,
      currentTotal: dto.figures.current_total,
      previousMonth: dto.figures.previous_month,
      previousTotal: dto.figures.previous_total,
      difference: dto.figures.difference,
      differencePercent: dto.figures.difference_percent,
      categories,
      transaction,
      budgets,
      merchants,
    },
  };
}

/** Asks one structured question; `period` applies to the period questions. */
export function askAssistant(question: AssistantAskRequest): Promise<AssistantAnswer> {
  return apiPost<ApiAnswerDto>("/api/v1/assistant/ask", {
    type: question.type,
    ...(question.period !== undefined ? { period: question.period } : {}),
  }).then(toAnswer);
}
