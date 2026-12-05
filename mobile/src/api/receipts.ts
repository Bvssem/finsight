/** Receipt OCR API calls: scan, last scan, attach, pending drafts (Phase 3). */
import { apiGet, apiPost } from "./client";
import { toDocumentItem, type ApiDocumentDto } from "./documents";
import {
  toTransaction,
  type ApiTransactionDto,
  type DocumentItem,
  type ReceiptScan,
  type Transaction,
} from "./types";

interface ApiReceiptScanDto {
  document: ApiDocumentDto;
  status: "parsed" | "partial" | "unparsed";
  merchant: string | null;
  date: string | null;
  amount: string | null;
  vat: string | null;
  vat_rate: number | null;
  confidence: number;
  ocr_confidence: number | null;
  text: string;
  scanned_at: string;
  matches: ApiTransactionDto[];
}

function toReceiptScan(dto: ApiReceiptScanDto): ReceiptScan {
  return {
    document: toDocumentItem(dto.document),
    status: dto.status,
    merchant: dto.merchant,
    date: dto.date,
    amount: dto.amount,
    vat: dto.vat,
    vatRate: dto.vat_rate,
    confidence: dto.confidence,
    ocrConfidence: dto.ocr_confidence,
    text: dto.text,
    scannedAt: dto.scanned_at,
    matches: dto.matches.map(toTransaction),
  };
}

/** OCR a stored receipt and get parsed fields + suggested transaction matches. */
export function scanReceipt(documentId: string): Promise<ReceiptScan> {
  return apiPost<ApiReceiptScanDto>(`/api/v1/receipts/${documentId}/scan`).then(toReceiptScan);
}

/** The latest stored scan of a receipt (matches recomputed server-side). */
export function fetchLastScan(documentId: string): Promise<ReceiptScan> {
  return apiGet<ApiReceiptScanDto>(`/api/v1/receipts/${documentId}/scan`).then(toReceiptScan);
}

/** Link a receipt document to one of the user's transactions. */
export function attachReceipt(documentId: string, transactionId: string): Promise<DocumentItem> {
  return apiPost<ApiDocumentDto>(`/api/v1/receipts/${documentId}/attach`, {
    transaction_id: transactionId,
  }).then(toDocumentItem);
}

/** Optional overrides sent when confirming a pending draft. */
export interface ConfirmDraftPayload {
  amount?: string;
  date?: string;
  note?: string;
  category_id?: string;
  account_id?: string;
}

/** Freeze the latest scan of a receipt into a pending draft (no transaction). */
export function createDraft(documentId: string): Promise<DocumentItem> {
  return apiPost<ApiDocumentDto>(`/api/v1/receipts/${documentId}/draft`).then(toDocumentItem);
}

/** Confirm a pending draft: creates the expense transaction and links it. */
export function confirmDraft(
  documentId: string,
  payload: ConfirmDraftPayload = {},
): Promise<{ transaction: Transaction; document: DocumentItem }> {
  return apiPost<{ transaction: ApiTransactionDto; document: ApiDocumentDto }>(
    `/api/v1/receipts/${documentId}/draft/confirm`,
    payload,
  ).then((dto) => ({
    transaction: toTransaction(dto.transaction),
    document: toDocumentItem(dto.document),
  }));
}

/** Drop the pending draft of a receipt (the stored scan stays). */
export function discardDraft(documentId: string): Promise<DocumentItem> {
  return apiPost<ApiDocumentDto>(`/api/v1/receipts/${documentId}/draft/discard`).then(
    toDocumentItem,
  );
}
