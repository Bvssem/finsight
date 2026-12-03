/** TanStack Query hooks for expense reports (JSON summary + PDF export). */
import { useMutation, useQuery } from "@tanstack/react-query";
import { File, Paths } from "expo-file-system";
import { downloadExpenseReportPdf, fetchExpenseReport } from "../api/reports";

export const REPORT_KEYS = {
  expenses: (month: string) => ["reports", "expenses", month] as const,
};

/** The monthly expense report of one "YYYY-MM" month. */
export function useExpenseReport(month: string) {
  return useQuery({
    queryKey: REPORT_KEYS.expenses(month),
    queryFn: () => fetchExpenseReport(month),
  });
}

/** Downloads the PDF export and writes it to the app cache directory. */
export function useExportReportPdf() {
  return useMutation({
    mutationFn: async (month: string) => {
      const { bytes, filename } = await downloadExpenseReportPdf(month);
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}
