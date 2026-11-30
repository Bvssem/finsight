/**
 * API base URL configuration.
 *
 * The URL comes from `extra.apiUrl` in app.json so it can be changed without
 * touching code (e.g. http://<LAN-IP>:8000 for a real device on the same
 * Wi-Fi). Production deployments MUST use HTTPS.
 */
import Constants from "expo-constants";

const FALLBACK_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  const raw = Constants.expoConfig?.extra?.apiUrl;
  if (typeof raw === "string" && raw.length > 0) {
    return raw.replace(/\/+$/, "");
  }
  return FALLBACK_URL;
}
