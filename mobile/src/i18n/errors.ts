/**
 * Maps backend error codes (and ApiRequestError instances) to French messages.
 * The backend returns English messages + machine codes; the UI shows French.
 */
import { ApiRequestError } from "../api/client";
import { t, type FrKey } from "./fr";

const CODE_TO_KEY: Record<string, FrKey> = {
  invalid_credentials: "errors.invalid_credentials",
  email_taken: "errors.email_taken",
  weak_password: "errors.weak_password",
  account_locked: "errors.account_locked",
  account_disabled: "errors.account_disabled",
  rate_limited: "errors.rate_limited",
  network_error: "errors.network_error",
  unauthorized: "errors.unauthorized",
  token_expired: "errors.token_expired",
  invalid_token: "errors.unauthorized",
  validation_error: "errors.validation_error",
};

export function mapApiErrorToFrench(error: unknown): string {
  if (error instanceof ApiRequestError) {
    const key = CODE_TO_KEY[error.code];
    return key !== undefined ? t(key) : t("errors.default");
  }
  return t("errors.default");
}
