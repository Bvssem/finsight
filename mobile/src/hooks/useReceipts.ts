/** TanStack Query hooks for receipt OCR (scan, attach, pending drafts). */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  attachReceipt,
  confirmDraft,
  createDraft,
  discardDraft,
  scanReceipt,
  type ConfirmDraftPayload,
} from "../api/receipts";
import { DOCUMENT_KEYS } from "./useDocuments";

export function useScanReceipt() {
  return useMutation({ mutationFn: (documentId: string) => scanReceipt(documentId) });
}

export function useAttachReceipt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, transactionId }: { documentId: string; transactionId: string }) =>
      attachReceipt(documentId, transactionId),
    onSuccess: () => {
      // The document row now shows its linked transaction.
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}

export function useCreateDraft() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => createDraft(documentId),
    onSuccess: () => {
      // The document row now carries its pending draft.
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}

export function useConfirmDraft() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, payload }: { documentId: string; payload?: ConfirmDraftPayload }) =>
      confirmDraft(documentId, payload),
    onSuccess: () => {
      // The document is now linked to the created transaction.
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}

export function useDiscardDraft() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => discardDraft(documentId),
    onSuccess: () => {
      // The pending draft disappeared from the document.
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}
