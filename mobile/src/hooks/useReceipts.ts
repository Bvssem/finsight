/** TanStack Query hooks for receipt OCR (scan + attach to a transaction). */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { attachReceipt, scanReceipt } from "../api/receipts";
import { DOCUMENT_KEYS } from "./useDocuments";

export function useScanReceipt() {
  return useMutation({ mutationFn: (documentId: string) => scanReceipt(documentId) });
}

export function useAttachReceipt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      documentId,
      transactionId,
    }: {
      documentId: string;
      transactionId: string;
    }) => attachReceipt(documentId, transactionId),
    onSuccess: () => {
      // The document row now shows its linked transaction.
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}
