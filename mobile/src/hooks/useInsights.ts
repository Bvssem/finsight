/** ML insights hooks (Phase 4): anomalies, recommendations, auto-label. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { autoLabelCategories, listAnomalies, listRecommendations } from "../api/ml";

/** The user's flagged outlier expenses (default 180-day window). */
export function useAnomalies(days?: number) {
  const query = useQuery({
    queryKey: ["ml", "anomalies", days ?? 180],
    queryFn: () => listAnomalies(days),
    staleTime: 60_000,
  });

  return {
    ...query,
    anomalies: query.data?.items ?? [],
    scanned: query.data?.scanned ?? 0,
    windowDays: query.data?.windowDays ?? 180,
  };
}

/** Deterministic budget recommendations computed from the user's history. */
export function useRecommendations() {
  const query = useQuery({
    queryKey: ["ml", "recommendations"],
    queryFn: () => listRecommendations(),
    staleTime: 60_000,
  });

  return {
    ...query,
    recommendations: query.data?.items ?? [],
  };
}

/**
 * Dry-run preview: how many unlabeled transactions the model would label.
 *
 * Read-only (the backend neither writes nor audits a dry run); the screen
 * uses it to describe the button before the user commits to it.
 */
export function useAutoLabelPreview() {
  const query = useQuery({
    queryKey: ["ml", "auto-label", "preview"],
    queryFn: () => autoLabelCategories(true),
    staleTime: 30_000,
  });

  return {
    ...query,
    preview: query.data ?? null,
  };
}

/**
 * Applies the auto-labeling for real (audited server-side).
 *
 * On success the transaction lists and the preview are invalidated: the
 * labeled transactions now carry a category, so every screen showing
 * transactions or category breakdowns must refetch.
 */
export function useAutoLabel() {
  const client = useQueryClient();

  return useMutation({
    mutationFn: () => autoLabelCategories(false),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["transactions"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      client.invalidateQueries({ queryKey: ["ml"] });
    },
  });
}
