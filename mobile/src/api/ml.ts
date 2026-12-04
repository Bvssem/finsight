/** ML smart categorization API calls (Sprint 8). */
import { apiGet } from "./client";
import type { MlSuggestResult, TransactionType } from "./types";

interface ApiSuggestionDto {
  category_id: string;
  name: string;
  color: string;
  kind: string;
  confidence: number;
}

/** Asks the per-user model for the most likely categories of a note. */
export function suggestCategories(
  note: string,
  type?: TransactionType,
  limit?: number,
): Promise<MlSuggestResult> {
  const params = new URLSearchParams({ note });
  if (type !== undefined) params.set("type", type);
  if (limit !== undefined) params.set("limit", String(limit));

  return apiGet<{ trained: boolean; samples: number; items: ApiSuggestionDto[] }>(
    `/api/v1/ml/suggest?${params.toString()}`,
  ).then((dto) => ({
    trained: dto.trained,
    samples: dto.samples,
    items: dto.items.map((item) => ({
      categoryId: item.category_id,
      name: item.name,
      color: item.color,
      kind: item.kind,
      confidence: item.confidence,
    })),
  }));
}
