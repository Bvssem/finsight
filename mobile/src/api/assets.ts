/** Asset API calls (Sprint 7): register, list with depreciation, delete. */
import { apiDelete, apiGet, apiPost } from "./client";
import type { Asset } from "./types";

interface ApiAssetDto {
  id: string;
  name: string;
  description: string | null;
  purchase_value: string;
  salvage_value: string;
  purchase_date: string;
  useful_years: number;
  annual_depreciation: string;
  accumulated_depreciation: string;
  book_value: string;
  created_at: string;
  version: number;
}

function toAsset(dto: ApiAssetDto): Asset {
  return {
    id: dto.id,
    name: dto.name,
    description: dto.description,
    purchaseValue: dto.purchase_value,
    salvageValue: dto.salvage_value,
    purchaseDate: dto.purchase_date,
    usefulYears: dto.useful_years,
    annualDepreciation: dto.annual_depreciation,
    accumulatedDepreciation: dto.accumulated_depreciation,
    bookValue: dto.book_value,
    createdAt: dto.created_at,
    version: dto.version,
  };
}

export interface AssetInput {
  name: string;
  description?: string | null;
  purchaseValue: string;
  salvageValue?: string | null;
  purchaseDate: string;
  usefulYears: number;
}

/** Register a fixed asset (immobilisation). */
export function createAsset(input: AssetInput): Promise<Asset> {
  return apiPost<ApiAssetDto>("/api/v1/assets", {
    name: input.name,
    description: input.description ?? null,
    purchase_value: input.purchaseValue,
    salvage_value: input.salvageValue ?? null,
    purchase_date: input.purchaseDate,
    useful_years: input.usefulYears,
  }).then(toAsset);
}

/** List the user's assets with the current depreciation summary. */
export function fetchAssets(): Promise<Asset[]> {
  return apiGet<{ items: ApiAssetDto[] }>("/api/v1/assets").then((dto) =>
    dto.items.map(toAsset),
  );
}

/** Delete an asset. */
export function deleteAsset(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/assets/${id}`);
}
