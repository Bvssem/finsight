/** Entity API calls (personal / professional buckets). */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type { ApiEntityDto, Entity, EntityKind } from "./types";
import { toEntity } from "./types";

export interface EntityInput {
  name: string;
  kind: EntityKind;
}

export interface EntityChanges {
  name?: string;
  kind?: EntityKind;
}

/** Lists the user's entities sorted by name. */
export function fetchEntities(): Promise<Entity[]> {
  return apiGet<{ items: ApiEntityDto[] }>("/api/v1/entities").then((dto) =>
    dto.items.map(toEntity),
  );
}

/** Creates an entity (409 entity_name_taken on duplicates). */
export function createEntity(input: EntityInput): Promise<Entity> {
  return apiPost<ApiEntityDto>("/api/v1/entities", {
    name: input.name,
    kind: input.kind,
  }).then(toEntity);
}

/** Updates an entity's name and/or kind. */
export function updateEntity(id: string, changes: EntityChanges): Promise<Entity> {
  return apiPatch<ApiEntityDto>(`/api/v1/entities/${id}`, {
    ...(changes.name !== undefined ? { name: changes.name } : {}),
    ...(changes.kind !== undefined ? { kind: changes.kind } : {}),
  }).then(toEntity);
}

/** Deletes an entity (409 entity_in_use while accounts reference it). */
export function deleteEntity(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/entities/${id}`);
}
