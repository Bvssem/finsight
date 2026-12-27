/** ML smart categorization API calls (Sprint 8) + insights (Phase 4). */
import { apiGet, apiPost } from "./client";
import type {
  AutoLabelResult,
  MlAnomaliesResult,
  MlRecommendationsResult,
  MlSuggestResult,
  TransactionScope,
  TransactionType,
} from "./types";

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

interface ApiAnomalyDto {
  transaction_id: string;
  category_id: string | null;
  category_name: string | null;
  note: string | null;
  date: string;
  amount: string;
  median: string;
  sample_size: number;
  z_score: number;
  severity: "medium" | "high";
}

/** Flags the user's recent expenses that are outliers for their category. */
export function listAnomalies(days?: number): Promise<MlAnomaliesResult> {
  const params = days !== undefined ? `?days=${String(days)}` : "";
  return apiGet<{ window_days: number; scanned: number; items: ApiAnomalyDto[] }>(
    `/api/v1/ml/anomalies${params}`,
  ).then((dto) => ({
    windowDays: dto.window_days,
    scanned: dto.scanned,
    items: dto.items.map((item) => ({
      transactionId: item.transaction_id,
      categoryId: item.category_id,
      categoryName: item.category_name,
      note: item.note,
      date: item.date,
      amount: item.amount,
      median: item.median,
      sampleSize: item.sample_size,
      zScore: item.z_score,
      severity: item.severity,
    })),
  }));
}

interface ApiRecommendationDto {
  kind: string;
  category_id: string | null;
  category_name: string | null;
  note: string | null;
  budget: string | null;
  spent: string | null;
  projection: string | null;
  amount: string | null;
  monthly_total: string | null;
  occurrences: number | null;
  months_present: number | null;
}

/** Deterministic budget recommendations from the user's own history. */
export function listRecommendations(): Promise<MlRecommendationsResult> {
  return apiGet<{ items: ApiRecommendationDto[] }>("/api/v1/ml/recommendations").then((dto) => ({
    items: dto.items.map((item) => ({
      kind: item.kind as MlRecommendationsResult["items"][number]["kind"],
      categoryId: item.category_id,
      categoryName: item.category_name,
      note: item.note,
      budget: item.budget,
      spent: item.spent,
      projection: item.projection,
      amount: item.amount,
      monthlyTotal: item.monthly_total,
      occurrences: item.occurrences,
      monthsPresent: item.months_present,
    })),
  }));
}

/** Applies (or previews with dryRun) the model to unlabeled transactions. */
export function autoLabelCategories(dryRun = false): Promise<AutoLabelResult> {
  return apiPost<{
    trained: boolean;
    candidates: number;
    labeled: number;
    skipped: number;
    average_confidence: number | null;
    items: {
      transaction_id: string;
      note: string;
      type: string;
      date: string;
      category_id: string;
      category_name: string;
      confidence: number;
    }[];
  }>("/api/v1/ml/auto-label", { dry_run: dryRun }).then((dto) => ({
    trained: dto.trained,
    candidates: dto.candidates,
    labeled: dto.labeled,
    skipped: dto.skipped,
    averageConfidence: dto.average_confidence,
    items: dto.items.map((item) => ({
      transactionId: item.transaction_id,
      note: item.note,
      type: item.type as AutoLabelResult["items"][number]["type"],
      date: item.date,
      categoryId: item.category_id,
      categoryName: item.category_name,
      confidence: item.confidence,
    })),
  }));
}

// ---------------------------------------------------------------------------
// Scope classification (task 9): per-user TF-IDF + LogisticRegression.
// ---------------------------------------------------------------------------

/** Which stage answered a scope suggestion. */
export type ScopeSuggestSource = "user_model" | "cold_start" | "rules";

export interface ScopeSuggestion {
  source: ScopeSuggestSource;
  scope: TransactionScope | null;
  confidence: number | null;
  labelled: number;
  minimumSamples: number;
  minimumPerClass: number;
}

interface ApiScopeSuggestDto {
  source: ScopeSuggestSource;
  scope: TransactionScope | null;
  confidence: number | null;
  labelled: number;
  minimum_samples: number;
  minimum_per_class: number;
}

/** Asks the per-user scope model for the likely scope of a note. */
export function suggestScope(note: string): Promise<ScopeSuggestion> {
  const params = new URLSearchParams({ note });
  return apiGet<ApiScopeSuggestDto>(`/api/v1/ml/scope/suggest?${params.toString()}`).then(
    (dto) => ({
      source: dto.source,
      scope: dto.scope,
      confidence: dto.confidence,
      labelled: dto.labelled,
      minimumSamples: dto.minimum_samples,
      minimumPerClass: dto.minimum_per_class,
    }),
  );
}

/** One class of the held-out metrics of a retrained model version. */
export interface ScopeClassMetrics {
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

export interface ScopeModelMetrics {
  accuracy: number;
  perClass: { personal: ScopeClassMetrics; professional: ScopeClassMetrics };
  /** rows = true, columns = predicted, order [personal, professional]. */
  confusionMatrix: number[][];
  trainSize: number;
  testSize: number;
  split: { testSize: number; stratified: boolean; randomState: number };
}

export interface ScopeModelVersion {
  trained: boolean;
  version: number | null;
  source: "user" | "cold_start" | null;
  labelled: number;
  classCounts: { personal: number; professional: number };
  minimumSamples: number;
  minimumPerClass: number;
  metrics?: ScopeModelMetrics;
  createdAt?: string;
}

interface ApiScopeModelDto {
  trained: boolean;
  version: number | null;
  source: "user" | "cold_start" | null;
  labelled: number;
  class_counts: { personal: number; professional: number };
  minimum_samples: number;
  minimum_per_class: number;
  metrics?: {
    accuracy: number;
    per_class: { personal: ScopeClassMetrics; professional: ScopeClassMetrics };
    confusion_matrix: number[][];
    train_size: number;
    test_size: number;
    split: { test_size: number; stratified: boolean; random_state: number };
  };
  created_at?: string;
}

function toScopeModelVersion(dto: ApiScopeModelDto): ScopeModelVersion {
  return {
    trained: dto.trained,
    version: dto.version,
    source: dto.source,
    labelled: dto.labelled,
    classCounts: dto.class_counts,
    minimumSamples: dto.minimum_samples,
    minimumPerClass: dto.minimum_per_class,
    ...(dto.metrics !== undefined
      ? {
          metrics: {
            accuracy: dto.metrics.accuracy,
            perClass: dto.metrics.per_class,
            confusionMatrix: dto.metrics.confusion_matrix,
            trainSize: dto.metrics.train_size,
            testSize: dto.metrics.test_size,
            split: {
              testSize: dto.metrics.split.test_size,
              stratified: dto.metrics.split.stratified,
              randomState: dto.metrics.split.random_state,
            },
          },
        }
      : {}),
    ...(dto.created_at !== undefined ? { createdAt: dto.created_at } : {}),
  };
}

/** Retrains the user's scope model and stores the next version. */
export function retrainScopeModel(): Promise<ScopeModelVersion> {
  return apiPost<ApiScopeModelDto>("/api/v1/ml/scope/retrain").then(toScopeModelVersion);
}

/** The active (latest) scope model version and its held-out metrics. */
export function getScopeMetrics(): Promise<ScopeModelVersion> {
  return apiGet<ApiScopeModelDto>("/api/v1/ml/scope/metrics").then(toScopeModelVersion);
}
