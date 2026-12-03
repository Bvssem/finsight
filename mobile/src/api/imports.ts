/** Import API calls: CSV text import, history and rollback. */
import { apiGet, apiPost } from "./client";
import type { ApiImportDto, ApiImportListDto, ImportItem, ImportList } from "./types";
import { toImportItem, toImportList } from "./types";

/** Import CSV text (mobile paste path); 422 import_row_errors when a row is invalid. */
export function importCsvText(
  filename: string,
  content: string,
  accountId: string | null = null,
): Promise<ImportItem> {
  return apiPost<ApiImportDto>("/api/v1/imports", {
    filename,
    content,
    account_id: accountId,
  }).then(toImportItem);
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
