/** ML category suggestions for the transaction form (Sprint 8). */
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { suggestCategories, suggestScope } from "../api/ml";
import type { TransactionType } from "../api/types";

/** Returns a value that only updates after `delayMs` of stability. */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);

  return debounced;
}

/**
 * Debounced suggestions for the note being typed.
 *
 * The query only fires for stable notes of 3+ characters (at most one
 * request per typing pause), and stays quiet while the user's history is
 * too small to train a model (`trained: false`).
 */
export function useCategorySuggestions(
  note: string,
  type: TransactionType | undefined,
  debounceMs = 500,
) {
  const debouncedNote = useDebouncedValue(note.trim(), debounceMs);
  const enabled = debouncedNote.length >= 3 && type !== undefined;

  const query = useQuery({
    queryKey: ["ml", "suggest", debouncedNote, type ?? ""],
    queryFn: () => suggestCategories(debouncedNote, type, 3),
    enabled,
    staleTime: 30_000,
  });

  return {
    ...query,
    suggestions: query.data?.items ?? [],
    trained: query.data?.trained ?? false,
  };
}

/**
 * Debounced scope suggestion for the note being typed (task 9).
 *
 * Fires for stable notes of 3+ characters; `scope` is null when neither the
 * per-user model nor the keyword rules were confident enough (the form then
 * shows no suggestion and lets the user pick by hand).
 */
export function useScopeSuggestion(note: string, debounceMs = 500) {
  const debouncedNote = useDebouncedValue(note.trim(), debounceMs);
  const enabled = debouncedNote.length >= 3;

  const query = useQuery({
    queryKey: ["ml", "scope-suggest", debouncedNote],
    queryFn: () => suggestScope(debouncedNote),
    enabled,
    staleTime: 30_000,
  });

  return {
    ...query,
    suggestion: query.data ?? null,
  };
}
