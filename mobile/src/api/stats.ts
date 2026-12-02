/** Statistics API calls (dashboard summary). Amounts are 3-decimal TND strings. */
import { apiGet } from "./client";
import type { ApiStatsSummaryDto, StatsSummary } from "./types";
import { toStatsSummary } from "./types";

/** Fetches the dashboard summary for the last `months` calendar months (1-12). */
export function fetchStatsSummary(months: number): Promise<StatsSummary> {
  return apiGet<ApiStatsSummaryDto>(`/api/v1/stats/summary?months=${months}`).then(toStatsSummary);
}
