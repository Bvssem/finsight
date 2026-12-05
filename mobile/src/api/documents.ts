/** Document API calls: GridFS archive (receipts) via base64 JSON uploads. */
import { apiDelete, apiGet, apiPost } from "./client";
import type { DocumentItem, ReceiptDraft } from "./types";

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
  uploaded_at: string;
  draft: ApiReceiptDraftDto | null;
}

export function toDocumentItem(dto: ApiDocumentDto): DocumentItem {
  return {
    id: dto.id,
    filename: dto.filename,
    contentType: dto.content_type,
    size: dto.size,
    sha256: dto.sha256,
    transactionId: dto.transaction_id,
    uploadedAt: dto.uploaded_at,
    draft: dto.draft !== null ? toReceiptDraft(dto.draft) : null,
  };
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

/** List the user's documents, newest first (optionally for one transaction). */
export function fetchDocuments(transactionId: string | null = null): Promise<DocumentItem[]> {
  const suffix = transactionId ? `?transaction_id=${transactionId}` : "";
  return apiGet<{ items: ApiDocumentDto[] }>(`/api/v1/documents${suffix}`).then((dto) =>
    dto.items.map(toDocumentItem),
  );
}

/** Delete a document from the archive. */
export function deleteDocument(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/documents/${id}`);
}
