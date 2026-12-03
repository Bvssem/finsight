/** Expense report API calls: monthly JSON summary and PDF export. */
import { apiGet, apiGetBinary } from "./client";
import type { ExpenseReport } from "./types";

interface ApiExpenseReportDto {
  month: string;
  month_title: string;
  currency: string;
  period: { date_from: string; date_to: string };
  total: string;
  count: number;
  categories: {
    category_id: string | null;
    name: string;
    color: string;
    count: number;
    total: string;
    share: number;
  }[];
  generated_at: string;
}

function toExpenseReport(dto: ApiExpenseReportDto): ExpenseReport {
  return {
    month: dto.month,
    monthTitle: dto.month_title,
    currency: dto.currency,
    period: { dateFrom: dto.period.date_from, dateTo: dto.period.date_to },
    total: dto.total,
    count: dto.count,
    categories: dto.categories.map((line) => ({
      categoryId: line.category_id,
      name: line.name,
      color: line.color,
      count: line.count,
      total: line.total,
      share: line.share,
    })),
    generatedAt: dto.generated_at,
  };
}

/** Monthly expense totals per category (JSON model for the app). */
export function fetchExpenseReport(month: string): Promise<ExpenseReport> {
  return apiGet<ApiExpenseReportDto>(`/api/v1/reports/expenses?month=${month}`).then(
    toExpenseReport,
  );
}

/** The same report as a PDF (raw bytes ready to write to a file). */
export async function downloadExpenseReportPdf(
  month: string,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const bytes = await apiGetBinary(`/api/v1/reports/expenses.pdf?month=${month}`);
  return { bytes, filename: `rapport-depenses-${month}.pdf` };
}
