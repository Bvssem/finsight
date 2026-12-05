/** Branch locator mapper tests (wire snake_case -> app camelCase). */
import { branchMapsUrl } from "../api/branches";
import type { Branch } from "../api/types";

describe("branchMapsUrl", () => {
  const branch: Branch = {
    id: "64b64f2f9e3f1a2b3c4d5e6f",
    provider: "sandbox",
    name: "Agence Centrale",
    type: "branch",
    city: "Tunis",
    address: "Avenue Habib Bourguiba",
    lat: 36.8065,
    lng: 10.1815,
    distanceKm: 1.2,
  };

  it("builds a geo: URI with the coordinates and a display query", () => {
    const url = branchMapsUrl(branch);
    expect(url.startsWith("geo:36.8065,10.1815?")).toBe(true);
    expect(url).toContain(encodeURIComponent("Agence Centrale, Tunis"));
  });
});
