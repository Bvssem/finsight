/** Import API calls: CSV text import, history, rollback, dry-run analysis. */
import { apiGet, apiPost } from "./client";
import type {
  ApiAnalyzeDto,
  ApiImportDto,
  ApiImportListDto,
  ImportAnalysis,
  ImportItem,
  ImportList,
} from "./types";
import { toImportAnalysis, toImportItem, toImportList } from "./types";

/**
 * Import CSV text (mobile paste path); 422 import_row_errors when a row is
 * invalid. `skipDuplicates` (default true) skips rows duplicating an earlier
 * row of the file or an existing transaction (same account, date, type,
 * exact TND amount, category); duplicates are counted either way.
 */
export function importCsvText(
  filename: string,
  content: string,
  accountId: string | null = null,
  skipDuplicates: boolean = true,
): Promise<ImportItem> {
  return apiPost<ApiImportDto>("/api/v1/imports", {
    filename,
    content,
    account_id: accountId,
    skip_duplicates: skipDuplicates,
  }).then(toImportItem);
}

/** Dry-run analysis: validates rows and detects duplicates, imports nothing. */
export function analyzeCsvText(
  filename: string,
  content: string,
  accountId: string | null = null,
): Promise<ImportAnalysis> {
  return apiPost<ApiAnalyzeDto>("/api/v1/imports/analyze", {
    filename,
    content,
    account_id: accountId,
  }).then(toImportAnalysis);
}

/** Paginated import history, newest first (completed, failed, rolled back). */
export function fetchImports(page = 1, pageSize = 20): Promise<ImportList> {
  return apiGet<ApiImportListDto>(`/api/v1/imports?page=${page}&page_size=${pageSize}`).then(
    toImportList,
  );
}

/** Roll back a completed import: deletes the transactions it created. */
export function rollbackImport(id: string): Promise<ImportItem> {
  return apiPost<ApiImportDto>(`/api/v1/imports/${id}/rollback`).then(toImportItem);
}
