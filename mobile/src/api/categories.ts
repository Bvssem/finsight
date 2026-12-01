/** Category API calls. */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type { ApiCategoryDto, Category, TransactionType } from "./types";
import { toCategory } from "./types";

export interface CategoryInput {
  name: string;
  kind: TransactionType;
  color?: string;
}

export function fetchCategories(kind?: TransactionType): Promise<Category[]> {
  const query = kind !== undefined ? `?kind=${kind}` : "";
  return apiGet<{ items: ApiCategoryDto[] }>(`/api/v1/categories${query}`).then((body) =>
    body.items.map(toCategory),
  );
}

export function createCategory(input: CategoryInput): Promise<Category> {
  return apiPost<ApiCategoryDto>(
    "/api/v1/categories",
    {
      name: input.name,
      kind: input.kind,
      ...(input.color !== undefined ? { color: input.color } : {}),
    },
    { auth: true },
  ).then(toCategory);
}

export function updateCategory(
  id: string,
  changes: { name?: string; color?: string },
): Promise<Category> {
  return apiPatch<ApiCategoryDto>(`/api/v1/categories/${id}`, changes).then(toCategory);
}

export function deleteCategory(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/categories/${id}`);
}
