/** Budget API calls. Limits and progress cross the wire as 3-decimal TND strings. */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type { ApiBudgetDto, ApiBudgetListDto, Budget, BudgetList } from "./types";
import { toBudget, toBudgetList } from "./types";

export interface BudgetInput {
  /** Expense category id, or null for a budget over ALL expenses of the month. */
  categoryId: string | null;
  /** "YYYY-MM" calendar month. */
  month: string;
  /** TND limit with exactly 3 decimals, dot separator (e.g. "500.000"). */
  amountLimit: string;
  /** Warning percentage (1-100); omitted = server default (80). */
  alertThreshold?: number;
}

export interface BudgetChanges {
  amountLimit?: string;
  alertThreshold?: number;
}

/** Lists the budgets of a month with their live progress (default: current month). */
export function fetchBudgets(month: string): Promise<BudgetList> {
  return apiGet<ApiBudgetListDto>(`/api/v1/budgets?month=${month}`).then(toBudgetList);
}

/** Fetches one budget with its progress. */
export function fetchBudget(id: string): Promise<Budget> {
  return apiGet<ApiBudgetDto>(`/api/v1/budgets/${id}`).then(toBudget);
}

/** Creates a monthly budget (409 budget_exists on duplicates). */
export function createBudget(input: BudgetInput): Promise<Budget> {
  return apiPost<ApiBudgetDto>("/api/v1/budgets", {
    category_id: input.categoryId,
    month: input.month,
    amount_limit: input.amountLimit,
    ...(input.alertThreshold !== undefined ? { alert_threshold: input.alertThreshold } : {}),
  }).then(toBudget);
}

/** Updates the limit and/or the alert threshold (category and month immutable). */
export function updateBudget(id: string, changes: BudgetChanges): Promise<Budget> {
  return apiPatch<ApiBudgetDto>(`/api/v1/budgets/${id}`, {
    ...(changes.amountLimit !== undefined ? { amount_limit: changes.amountLimit } : {}),
    ...(changes.alertThreshold !== undefined ? { alert_threshold: changes.alertThreshold } : {}),
  }).then(toBudget);
}

/** Deletes a budget. */
export function deleteBudget(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/budgets/${id}`);
}
