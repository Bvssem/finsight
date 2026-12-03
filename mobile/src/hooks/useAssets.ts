/** TanStack Query hooks for fixed assets (Sprint 7). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createAsset, deleteAsset, fetchAssets, type AssetInput } from "../api/assets";

export const ASSET_KEYS = {
  all: ["assets"] as const,
};

export function useAssets() {
  return useQuery({
    queryKey: ASSET_KEYS.all,
    queryFn: () => fetchAssets(),
  });
}

export function useCreateAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AssetInput) => createAsset(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ASSET_KEYS.all });
    },
  });
}

export function useDeleteAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteAsset(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ASSET_KEYS.all });
    },
  });
}
