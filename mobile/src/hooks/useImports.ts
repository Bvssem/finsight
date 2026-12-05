/** TanStack Query hooks for imports (history, import, rollback, analysis). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { analyzeCsvText, fetchImports, importCsvText, rollbackImport } from "../api/imports";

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
      skipDuplicates,
    }: {
      filename: string;
      content: string;
      accountId?: string | null;
      skipDuplicates?: boolean;
    }) => importCsvText(filename, content, accountId ?? null, skipDuplicates ?? true),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: IMPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

/** Dry-run analysis of CSV text: reports invalid rows and duplicates. */
export function useAnalyzeCsvText() {
  return useMutation({
    mutationFn: ({
      filename,
      content,
      accountId,
    }: {
      filename: string;
      content: string;
      accountId?: string | null;
    }) => analyzeCsvText(filename, content, accountId ?? null),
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
