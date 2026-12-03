/** TanStack Query hooks for imports (history, CSV text import, rollback). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchImports, importCsvText, rollbackImport } from "../api/imports";

export const IMPORT_KEYS = {
  all: ["imports"] as const,
  list: (page: number) => ["imports", "list", page] as const,
};

/** Import history page (newest first). */
export function useImports(page = 1) {
  return useQuery({
    queryKey: IMPORT_KEYS.list(page),
    queryFn: () => fetchImports(page),
  });
}

export function useImportCsvText() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      filename,
      content,
      accountId,
    }: {
      filename: string;
      content: string;
      accountId?: string | null;
    }) => importCsvText(filename, content, accountId ?? null),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: IMPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

export function useRollbackImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => rollbackImport(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: IMPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}
