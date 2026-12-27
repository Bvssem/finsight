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
  not_found: "errors.not_found",
  invalid_id: "errors.invalid_id",
  category_name_taken: "errors.category_name_taken",
  category_in_use: "errors.category_in_use",
  category_not_found: "errors.category_not_found",
  category_kind_mismatch: "errors.category_kind_mismatch",
  budget_exists: "errors.budget_exists",
  current_password_invalid: "errors.current_password_invalid",
  entity_name_taken: "errors.entity_name_taken",
  entity_in_use: "errors.entity_in_use",
  entity_not_found: "errors.entity_not_found",
  account_name_taken: "errors.account_name_taken",
  account_in_use: "errors.account_in_use",
  account_not_found: "errors.account_not_found",
  account_archived: "errors.account_archived",
  import_invalid_file: "imports.error.import_invalid_file",
  import_file_too_large: "imports.error.import_file_too_large",
  import_already_rolled_back: "imports.error.import_already_rolled_back",
  bank_link_exists: "bank.error.bank_link_exists",
  bank_provider_unknown: "bank.error.bank_provider_unknown",
  document_invalid_type: "errors.default",
  document_too_large: "errors.default",
  document_tag_limit: "receipts.error.document_tag_limit",
  document_tag_not_found: "receipts.error.document_tag_not_found",
  ocr_unavailable: "receipts.error.ocr_unavailable",
  ocr_unsupported_type: "receipts.error.ocr_unsupported_type",
  receipt_draft_no_scan: "receipts.error.receipt_draft_no_scan",
  receipt_draft_no_amount: "receipts.error.receipt_draft_no_amount",
  receipt_draft_exists: "receipts.error.receipt_draft_exists",
  receipt_draft_not_found: "receipts.error.receipt_draft_not_found",
  document_already_linked: "receipts.error.document_already_linked",
  ledger_account_not_found: "errors.default",
  journal_lines: "journal.validation.lines",
  journal_unbalanced: "journal.validation.unbalanced",
  journal_line_one_side: "journal.validation.oneSide",
  vat_rate_invalid: "journal.validation.vatRate",
  vat_amount_required: "journal.validation.vatAmount",
  journal_already_reversed: "journal.validation.alreadyReversed",
  journal_is_reversal: "journal.validation.isReversal",
  vat_rates_invalid: "accounting.vatRatesError",
  asset_name_taken: "assets.error.nameTaken",
  asset_not_found: "errors.default",
  asset_value_invalid: "assets.error.value",
  expense_report_not_draft: "expenseReports.error.notDraft",
  expense_report_invalid_transition: "expenseReports.error.invalidTransition",
  expense_report_transaction_invalid: "expenseReports.error.transactionInvalid",
  expense_report_transaction_in_use: "expenseReports.error.transactionInUse",
  expense_report_self_decision: "expenseReports.error.selfDecision",
  transaction_in_expense_report: "expenseReports.error.transactionInReport",
};

export function mapApiErrorToFrench(error: unknown): string {
  if (error instanceof ApiRequestError) {
    const key = CODE_TO_KEY[error.code];
    return key !== undefined ? t(key) : t("errors.default");
  }
  return t("errors.default");
}
