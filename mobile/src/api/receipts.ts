/** Receipt OCR API calls: scan, last scan, attach to a transaction. */
import { apiGet, apiPost } from "./client";
import { toDocumentItem, type ApiDocumentDto } from "./documents";
import {
  toTransaction,
  type ApiTransactionDto,
  type DocumentItem,
  type ReceiptScan,
} from "./types";

interface ApiReceiptScanDto {
  document: ApiDocumentDto;
  status: "parsed" | "partial" | "unparsed";
  merchant: string | null;
  date: string | null;
  amount: string | null;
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
