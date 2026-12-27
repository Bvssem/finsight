/** Expense report (note de frais) API calls — Phase 7. Amounts cross the
 * wire as 3-decimal TND strings; the total is always computed server-side. */
import { apiDelete, apiGet, apiGetBinary, apiPatch, apiPost } from "./client";
import type { ExpenseReportItem, ExpenseReportList, ExpenseReportStatus } from "./types";

interface ApiExpenseReportLineDto {
  id: string;
  date: string | null;
  amount: string | null;
  note: string | null;
  category: string | null;
  category_color: string | null;
  missing: boolean;
}

interface ApiExpenseReportDto {
  id: string;
  title: string;
  period: string | null;
  status: ExpenseReportStatus;
  transaction_count: number;
  total: string;
  created_at: string;
  updated_at: string;
  version: number;
  submitted_at: string | null;
  decided_at: string | null;
  decided_by: string | null;
  rejection_reason: string | null;
  transactions: ApiExpenseReportLineDto[] | null;
}

interface ApiExpenseReportListDto {
  items: ApiExpenseReportDto[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface ExpenseReportFilters {
  page?: number;
  pageSize?: number;
  status?: ExpenseReportStatus;
}

export interface ExpenseReportInput {
  title: string;
  /** Optional "YYYY-MM" label; null clears it. */
  period: string | null;
  transactionIds: string[];
}

function toExpenseReport(dto: ApiExpenseReportDto): ExpenseReportItem {
  return {
    id: dto.id,
    title: dto.title,
    period: dto.period,
    status: dto.status,
    transactionCount: dto.transaction_count,
    total: dto.total,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
    submittedAt: dto.submitted_at,
    decidedAt: dto.decided_at,
    decidedBy: dto.decided_by,
    rejectionReason: dto.rejection_reason,
    transactions:
      dto.transactions === null
        ? null
        : dto.transactions.map((line) => ({
            id: line.id,
            date: line.date,
            amount: line.amount,
            note: line.note,
            category: line.category,
            categoryColor: line.category_color,
            missing: line.missing,
          })),
  };
}

function buildQuery(filters: ExpenseReportFilters): string {
  const params = new URLSearchParams();
  if (filters.page !== undefined) {
    params.set("page", String(filters.page));
  }
  if (filters.pageSize !== undefined) {
    params.set("page_size", String(filters.pageSize));
  }
  if (filters.status !== undefined) {
    params.set("status", filters.status);
  }
  const query = params.toString();
  return query === "" ? "" : `?${query}`;
}

export function fetchExpenseReports(
  filters: ExpenseReportFilters = {},
): Promise<ExpenseReportList> {
  return apiGet<ApiExpenseReportListDto>(`/api/v1/expense-reports${buildQuery(filters)}`).then(
    (dto) => ({
      items: dto.items.map(toExpenseReport),
      page: dto.page,
      pageSize: dto.page_size,
      total: dto.total,
      totalPages: dto.total_pages,
    }),
  );
}

export function fetchExpenseReport(id: string): Promise<ExpenseReportItem> {
  return apiGet<ApiExpenseReportDto>(`/api/v1/expense-reports/${id}`).then(toExpenseReport);
}

export function createExpenseReport(input: ExpenseReportInput): Promise<ExpenseReportItem> {
  return apiPost<ApiExpenseReportDto>("/api/v1/expense-reports", {
    title: input.title,
    period: input.period,
    transaction_ids: input.transactionIds,
  }).then(toExpenseReport);
}

/** Edit a draft (editing a rejected report reopens it as a draft). */
export function updateExpenseReport(
  id: string,
  changes: Partial<ExpenseReportInput>,
): Promise<ExpenseReportItem> {
  return apiPatch<ApiExpenseReportDto>(`/api/v1/expense-reports/${id}`, {
    ...(changes.title !== undefined ? { title: changes.title } : {}),
    ...(changes.period !== undefined ? { period: changes.period } : {}),
    ...(changes.transactionIds !== undefined ? { transaction_ids: changes.transactionIds } : {}),
  }).then(toExpenseReport);
}

export function deleteExpenseReport(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/expense-reports/${id}`);
}

/** draft -> submitted (owner action). */
export function submitExpenseReport(id: string): Promise<ExpenseReportItem> {
  return apiPost<ApiExpenseReportDto>(`/api/v1/expense-reports/${id}/submit`).then(toExpenseReport);
}

/** The note de frais as a PDF (raw bytes ready to write to a file). */
export async function downloadExpenseReportPdf(
  id: string,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const bytes = await apiGetBinary(`/api/v1/expense-reports/${id}/pdf`);
  return { bytes, filename: `note-de-frais-${id}.pdf` };
}
