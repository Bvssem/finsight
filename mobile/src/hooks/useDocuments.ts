/** TanStack Query hooks for documents (GridFS receipts).
 *
 * Task 11: paginated + filterable list (search over filename/tags, tag filter,
 * retention flag) and tag / retention mutations.
 */
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  addDocumentTag,
  deleteDocument,
  fetchDocuments,
  removeDocumentTag,
  updateDocumentRetention,
  uploadDocument,
  type DocumentFilters,
} from "../api/documents";

export const DOCUMENT_KEYS = {
  all: ["documents"] as const,
  list: (filters: DocumentFilters) => ["documents", "list", filters] as const,
};

/** The user's documents, newest first, filtered and paginated ("Charger plus"). */
export function useDocumentsInfinite(filters: DocumentFilters = {}) {
  return useInfiniteQuery({
    queryKey: DOCUMENT_KEYS.list(filters),
    queryFn: ({ pageParam }) => fetchDocuments({ ...filters, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.totalPages ? lastPage.page + 1 : undefined,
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
        queryKey: DOCUMENT_KEYS.list({ transactionId: variables.transactionId ?? null }),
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

export function useAddDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, tag }: { id: string; tag: string }) => addDocumentTag(id, tag),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}

export function useRemoveDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, tag }: { id: string; tag: string }) => removeDocumentTag(id, tag),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}

export function useUpdateDocumentRetention() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, retention }: { id: string; retention: boolean }) =>
      updateDocumentRetention(id, retention),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: DOCUMENT_KEYS.all });
    },
  });
}
