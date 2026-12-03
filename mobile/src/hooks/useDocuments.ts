/** TanStack Query hooks for documents (GridFS receipts). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { deleteDocument, fetchDocuments, uploadDocument } from "../api/documents";

export const DOCUMENT_KEYS = {
  all: ["documents"] as const,
  list: (transactionId: string | null) => ["documents", "list", transactionId ?? "all"] as const,
};

/** The user's documents, optionally filtered by transaction. */
export function useDocuments(transactionId: string | null = null) {
  return useQuery({
    queryKey: DOCUMENT_KEYS.list(transactionId),
    queryFn: () => fetchDocuments(transactionId),
  });
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      filename,
      contentBase64,
      transactionId,
    }: {
      filename: string;
      contentBase64: string;
      transactionId?: string | null;
    }) => uploadDocument(filename, contentBase64, transactionId ?? null),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: DOCUMENT_KEYS.list(variables.transactionId ?? null),
      });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteDocument(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}
