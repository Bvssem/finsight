/** Document API calls: GridFS archive (receipts) via base64 JSON uploads.
 *
 * Task 11: the list endpoint is paginated and filterable (search over the
 * filename and tags, tag filter, retention flag); documents carry tags and a
 * retention flag.
 */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type { DocumentItem, DocumentList, ReceiptDraft } from "./types";

export interface ApiReceiptDraftDto {
  status: "pending" | "confirmed";
  amount: string;
  date: string | null;
  note: string | null;
  created_at: string;
  transaction_id: string | null;
  confirmed_at?: string | null;
}

export function toReceiptDraft(dto: ApiReceiptDraftDto): ReceiptDraft {
  return {
    status: dto.status,
    amount: dto.amount,
    date: dto.date,
    note: dto.note,
    createdAt: dto.created_at,
    transactionId: dto.transaction_id,
    confirmedAt: dto.confirmed_at ?? null,
  };
}

export interface ApiDocumentDto {
  id: string;
  filename: string;
  content_type: string;
  size: number;
  sha256: string;
  transaction_id: string | null;
  tags: string[] | null;
  retention: boolean | null;
  uploaded_at: string;
  draft: ApiReceiptDraftDto | null;
}

export interface ApiDocumentListDto {
  items: ApiDocumentDto[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export function toDocumentItem(dto: ApiDocumentDto): DocumentItem {
  return {
    id: dto.id,
    filename: dto.filename,
    contentType: dto.content_type,
    size: dto.size,
    sha256: dto.sha256,
    transactionId: dto.transaction_id,
    tags: dto.tags ?? [],
    retention: dto.retention ?? false,
    uploadedAt: dto.uploaded_at,
    draft: dto.draft !== null ? toReceiptDraft(dto.draft) : null,
  };
}

export interface DocumentFilters {
  transactionId?: string | null;
  /** Substring search over the filename and the tags (case/accent-insensitive). */
  q?: string;
  /** Only documents carrying ALL these tags. */
  tags?: string[];
  /** true: only retention-flagged; false: only unflagged; undefined: all. */
  retention?: boolean;
  page?: number;
  pageSize?: number;
}

function buildQuery(filters: DocumentFilters): string {
  const params = new URLSearchParams();
  if (
    filters.transactionId !== undefined &&
    filters.transactionId !== null &&
    filters.transactionId !== ""
  ) {
    params.set("transaction_id", filters.transactionId);
  }
  if (filters.q !== undefined && filters.q !== "") {
    params.set("q", filters.q);
  }
  if (filters.tags !== undefined && filters.tags.length > 0) {
    params.set("tags", filters.tags.join(","));
  }
  if (filters.retention !== undefined) {
    params.set("retention", String(filters.retention));
  }
  if (filters.page !== undefined) {
    params.set("page", String(filters.page));
  }
  if (filters.pageSize !== undefined) {
    params.set("page_size", String(filters.pageSize));
  }
  const query = params.toString();
  return query === "" ? "" : `?${query}`;
}

/** Upload a document as base64 (expo-image-picker returns base64 directly). */
export function uploadDocument(
  filename: string,
  contentBase64: string,
  transactionId: string | null = null,
): Promise<DocumentItem> {
  return apiPost<ApiDocumentDto>("/api/v1/documents", {
    filename,
    content_base64: contentBase64,
    transaction_id: transactionId,
  }).then(toDocumentItem);
}

/** List the user's documents, newest first (paginated, filterable). */
export function fetchDocuments(filters: DocumentFilters = {}): Promise<DocumentList> {
  return apiGet<ApiDocumentListDto>(`/api/v1/documents${buildQuery(filters)}`).then((dto) => ({
    items: dto.items.map(toDocumentItem),
    page: dto.page,
    pageSize: dto.page_size,
    total: dto.total,
    totalPages: dto.total_pages,
  }));
}

/** Add one tag to a document (idempotent server-side). */
export function addDocumentTag(id: string, tag: string): Promise<DocumentItem> {
  return apiPost<ApiDocumentDto>(`/api/v1/documents/${id}/tags`, { tag }).then(toDocumentItem);
}

/** Remove one tag from a document (matched case/accent-insensitively). */
export function removeDocumentTag(id: string, tag: string): Promise<DocumentItem> {
  return apiDelete<ApiDocumentDto>(`/api/v1/documents/${id}/tags/${encodeURIComponent(tag)}`).then(
    toDocumentItem,
  );
}

/** Set or clear the retention flag. */
export function updateDocumentRetention(id: string, retention: boolean): Promise<DocumentItem> {
  return apiPatch<ApiDocumentDto>(`/api/v1/documents/${id}`, { retention }).then(toDocumentItem);
}

/** Delete a document from the archive. */
export function deleteDocument(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/documents/${id}`);
}
