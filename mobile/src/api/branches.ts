/** Branch / ATM locator API calls (Sprint 8, sandbox demo catalog). */
import { apiGet } from "./client";
import type { Branch, BranchList } from "./types";

interface ApiBranchDto {
  id: string;
  provider: string;
  name: string;
  type: "branch" | "atm";
  city: string;
  address: string;
  lat: number;
  lng: number;
  distance_km: number;
}

function toBranch(dto: ApiBranchDto): Branch {
  return {
    id: dto.id,
    provider: dto.provider,
    name: dto.name,
    type: dto.type,
    city: dto.city,
    address: dto.address,
    lat: dto.lat,
    lng: dto.lng,
    distanceKm: dto.distance_km,
  };
}

export interface BranchQuery {
  lat: number;
  lng: number;
  radiusKm?: number;
  type?: "branch" | "atm";
  provider?: string;
}

/** Branches and ATMs within the radius, nearest first. */
export function fetchBranches(query: BranchQuery): Promise<BranchList> {
  const params = new URLSearchParams({
    lat: String(query.lat),
    lng: String(query.lng),
  });
  if (query.radiusKm !== undefined) params.set("radius_km", String(query.radiusKm));
  if (query.type !== undefined) params.set("type", query.type);
  if (query.provider !== undefined) params.set("provider", query.provider);

  return apiGet<{
    origin: { lat: number; lng: number; radius_km: number };
    items: ApiBranchDto[];
    total: number;
  }>(`/api/v1/branches?${params.toString()}`).then((dto) => ({
    origin: { lat: dto.origin.lat, lng: dto.origin.lng, radiusKm: dto.origin.radius_km },
    items: dto.items.map(toBranch),
    total: dto.total,
  }));
}

/** Opens the given branch in the platform maps app (geo: URI). */
export function branchMapsUrl(branch: Branch): string {
  return `geo:${branch.lat},${branch.lng}?q=${encodeURIComponent(`${branch.name}, ${branch.city}`)}`;
}
