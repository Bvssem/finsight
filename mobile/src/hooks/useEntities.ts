/** TanStack Query hooks for entities (list + CRUD mutations). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createEntity,
  deleteEntity,
  fetchEntities,
  updateEntity,
  type EntityChanges,
  type EntityInput,
} from "../api/entities";

export const ENTITY_KEYS = {
  all: ["entities"] as const,
};

/** All entities of the user, sorted by name. */
export function useEntities() {
  return useQuery({
    queryKey: ENTITY_KEYS.all,
    queryFn: fetchEntities,
  });
}

export function useCreateEntity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: EntityInput) => createEntity(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ENTITY_KEYS.all });
    },
  });
}

export function useUpdateEntity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: EntityChanges }) =>
      updateEntity(id, changes),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ENTITY_KEYS.all });
    },
  });
}

export function useDeleteEntity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteEntity(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ENTITY_KEYS.all });
    },
  });
}
