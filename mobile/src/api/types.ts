/** Shared API types (wire format uses snake_case, mapped to camelCase below). */

export type UserRole = "user" | "admin";

export interface ApiUserDto {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  version: number;
}

export interface AuthTokensDto {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: ApiUserDto;
}

/** camelCase application-side user model. */
export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  isActive: boolean;
  createdAt: string;
  version: number;
}

export interface AuthTokens {
  accessToken: string;
  refreshToken: string;
  expiresInSeconds: number;
}

export function toAuthUser(dto: ApiUserDto): AuthUser {
  return {
    id: dto.id,
    email: dto.email,
    fullName: dto.full_name,
    role: dto.role,
    isActive: dto.is_active,
    createdAt: dto.created_at,
    version: dto.version,
  };
}

export function toAuthTokens(dto: AuthTokensDto): AuthTokens {
  return {
    accessToken: dto.access_token,
    refreshToken: dto.refresh_token,
    expiresInSeconds: dto.expires_in,
  };
}

// ---------------------------------------------------------------------------
// Transactions & categories (Sprint 2)
// ---------------------------------------------------------------------------

export type TransactionType = "income" | "expense";

/** Optional transaction scope (task 9): personal vs professional usage. */
export type TransactionScope = "personal" | "professional";

export interface ApiCategoryDto {
  id: string;
  name: string;
  kind: TransactionType;
  color: string;
  created_at: string;
  version: number;
}

/** camelCase application-side category model. */
export interface Category {
  id: string;
  name: string;
  kind: TransactionType;
  color: string;
  createdAt: string;
  version: number;
}

export function toCategory(dto: ApiCategoryDto): Category {
  return {
    id: dto.id,
    name: dto.name,
    kind: dto.kind,
    color: dto.color,
    createdAt: dto.created_at,
    version: dto.version,
  };
}

export interface ApiTransactionDto {
  id: string;
  type: TransactionType;
  /** TND amount as a 3-decimal string, e.g. "125.500" (never a float). */
  amount: string;
  currency: string;
  category: ApiCategoryDto | null;
  account: ApiAccountEmbeddedDto | null;
  note: string | null;
  date: string;
  created_at: string;
  version: number;
  /** Optional usage scope (task 9); null when the user never set one. */
  scope: TransactionScope | null;

  /** Optional WGS84 coordinates (decimal degrees); null when unlocated. */
  latitude: number | null;
  longitude: number | null;
}

/** camelCase application-side transaction model. */
export interface Transaction {
  id: string;
  type: TransactionType;
  amount: string;
  currency: string;
  category: Category | null;
  account: AccountEmbedded | null;
  note: string | null;
  date: string;
  createdAt: string;
  version: number;
  scope: TransactionScope | null;

  /** Optional WGS84 coordinates (decimal degrees); null when unlocated. */
  latitude: number | null;
  longitude: number | null;
}

export interface ApiTransactionListDto {
  items: ApiTransactionDto[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface TransactionList {
  items: Transaction[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

export function toTransaction(dto: ApiTransactionDto): Transaction {
  return {
    id: dto.id,
    type: dto.type,
    amount: dto.amount,
    currency: dto.currency,
    category: dto.category === null ? null : toCategory(dto.category),
    account: dto.account === null ? null : toAccountEmbedded(dto.account),
    note: dto.note,
    date: dto.date,
    createdAt: dto.created_at,
    version: dto.version,
    scope: dto.scope,

    latitude: dto.latitude,
    longitude: dto.longitude,
  };
}

export function toTransactionList(dto: ApiTransactionListDto): TransactionList {
  return {
    items: dto.items.map(toTransaction),
    page: dto.page,
    pageSize: dto.page_size,
    total: dto.total,
    totalPages: dto.total_pages,
  };
}

// ---------------------------------------------------------------------------
// Statistics (Sprint 3)
// ---------------------------------------------------------------------------

export interface ApiCategoryBucketDto {
  category_id: string | null;
  name: string;
  color: string;
  total: string;
  count: number;
  share: number;
}

export interface ApiMonthlyPointDto {
  month: string;
  income: string;
  expense: string;
  balance: string;
}

export interface ApiStatsSummaryDto {
  currency: string;
  months: number;
  period: { date_from: string; date_to: string };
  totals: { income: string; expense: string; balance: string };
  by_category: { expense: ApiCategoryBucketDto[]; income: ApiCategoryBucketDto[] };
  monthly: ApiMonthlyPointDto[];
}

/** camelCase application-side models for the dashboard. */
export interface CategoryBucket {
  categoryId: string | null;
  name: string;
  color: string;
  total: string;
  count: number;
  share: number;
}

export interface MonthlyPoint {
  month: string;
  income: string;
  expense: string;
  balance: string;
}

export interface StatsSummary {
  currency: string;
  months: number;
  period: { dateFrom: string; dateTo: string };
  totals: { income: string; expense: string; balance: string };
  byCategory: { expense: CategoryBucket[]; income: CategoryBucket[] };
  monthly: MonthlyPoint[];
}

function toCategoryBucket(dto: ApiCategoryBucketDto): CategoryBucket {
  return {
    categoryId: dto.category_id,
    name: dto.name,
    color: dto.color,
    total: dto.total,
    count: dto.count,
    share: dto.share,
  };
}

export function toStatsSummary(dto: ApiStatsSummaryDto): StatsSummary {
  return {
    currency: dto.currency,
    months: dto.months,
    period: { dateFrom: dto.period.date_from, dateTo: dto.period.date_to },
    totals: { ...dto.totals },
    byCategory: {
      expense: dto.by_category.expense.map(toCategoryBucket),
      income: dto.by_category.income.map(toCategoryBucket),
    },
    monthly: dto.monthly.map((point) => ({ ...point })),
  };
}

// ---------------------------------------------------------------------------
// Budgets (Sprint 4)
// ---------------------------------------------------------------------------

export type BudgetState = "ok" | "warning" | "exceeded";

export interface ApiBudgetDto {
  id: string;
  /** "YYYY-MM" calendar month. */
  month: string;
  category: ApiCategoryDto | null;
  amount_limit: string;
  alert_threshold: number;
  spent: string;
  remaining: string;
  /** Spend-to-limit ratio, 4 decimals; may exceed 1 when overspent. */
  percentage: number;
  state: BudgetState;
  created_at: string;
  updated_at: string;
  version: number;
}

/** camelCase application-side budget model (progress included). */
export interface Budget {
  id: string;
  month: string;
  category: Category | null;
  amountLimit: string;
  alertThreshold: number;
  spent: string;
  remaining: string;
  percentage: number;
  state: BudgetState;
  createdAt: string;
  updatedAt: string;
  version: number;
}

export interface ApiBudgetListDto {
  month: string;
  items: ApiBudgetDto[];
}

export interface BudgetList {
  month: string;
  items: Budget[];
}

export function toBudget(dto: ApiBudgetDto): Budget {
  return {
    id: dto.id,
    month: dto.month,
    category: dto.category === null ? null : toCategory(dto.category),
    amountLimit: dto.amount_limit,
    alertThreshold: dto.alert_threshold,
    spent: dto.spent,
    remaining: dto.remaining,
    percentage: dto.percentage,
    state: dto.state,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
  };
}

export function toBudgetList(dto: ApiBudgetListDto): BudgetList {
  return {
    month: dto.month,
    items: dto.items.map(toBudget),
  };
}

// ---------------------------------------------------------------------------
// Entities & accounts (Sprint 5)
// ---------------------------------------------------------------------------

export type EntityKind = "personal" | "professional";

export interface ApiEntityDto {
  id: string;
  name: string;
  kind: EntityKind;
  created_at: string;
  updated_at: string;
  version: number;
}

/** camelCase application-side entity model. */
export interface Entity {
  id: string;
  name: string;
  kind: EntityKind;
  createdAt: string;
  updatedAt: string;
  version: number;
}

export function toEntity(dto: ApiEntityDto): Entity {
  return {
    id: dto.id,
    name: dto.name,
    kind: dto.kind,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
  };
}

export type AccountType = "cash" | "bank" | "card" | "savings";

export interface ApiAccountEmbeddedDto {
  id: string;
  name: string;
  type: AccountType;
}

/** Account summary embedded in transactions. */
export interface AccountEmbedded {
  id: string;
  name: string;
  type: AccountType;
}

export function toAccountEmbedded(dto: ApiAccountEmbeddedDto): AccountEmbedded {
  return { id: dto.id, name: dto.name, type: dto.type };
}

export interface ApiAccountDto {
  id: string;
  name: string;
  type: AccountType;
  currency: string;
  entity: ApiEntityDto | null;
  /** Signed 3-decimal TND string (may be negative for overdrafts). */
  opening_balance: string;
  /** opening_balance + income - expense over the linked transactions. */
  balance: string;
  archived: boolean;
  created_at: string;
  updated_at: string;
  version: number;
}

/** camelCase application-side account model (computed balance included). */
export interface Account {
  id: string;
  name: string;
  type: AccountType;
  currency: string;
  entity: Entity | null;
  openingBalance: string;
  balance: string;
  archived: boolean;
  createdAt: string;
  updatedAt: string;
  version: number;
}

export interface ApiAccountListDto {
  items: ApiAccountDto[];
}

export interface AccountList {
  items: Account[];
}

export function toAccount(dto: ApiAccountDto): Account {
  return {
    id: dto.id,
    name: dto.name,
    type: dto.type,
    currency: dto.currency,
    entity: dto.entity === null ? null : toEntity(dto.entity),
    openingBalance: dto.opening_balance,
    balance: dto.balance,
    archived: dto.archived,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
  };
}

export function toAccountList(dto: ApiAccountListDto): AccountList {
  return { items: dto.items.map(toAccount) };
}

// ---------------------------------------------------------------------------
// Imports / bank sync / documents (Sprint 5)
// ---------------------------------------------------------------------------

/** Import sources: file uploads or a bank synchronization. */
export type ImportSource = "csv" | "excel" | "bank_sandbox";

/** completed → rollback possible; failed → row errors kept; rolled_back → undone. */
export type ImportStatus = "completed" | "failed" | "rolled_back";

export interface ImportCounts {
  rows: number;
  imported: number;
  skipped: number;
  /** Rows detected as duplicates (Phase 1); 0 for bank sync records. */
  duplicates: number;
}

export interface RowError {
  row: number;
  field: string | null;
  message: string;
}

export interface ImportItem {
  id: string;
  source: ImportSource;
  filename: string;
  account: { id: string; name: string; type: string; currency: string } | null;
  status: ImportStatus;
  counts: ImportCounts;
  rowErrors: RowError[];
  createdAt: string;
  updatedAt: string;
  version: number;
}

export interface ApiImportDto {
  id: string;
  source: ImportSource;
  filename: string;
  account: { id: string; name: string; type: string; currency: string } | null;
  status: ImportStatus;
  counts: { rows: number; imported: number; skipped: number; duplicates: number };
  row_errors: { row: number; field: string | null; message: string }[];
  created_at: string;
  updated_at: string;
  version: number;
}

export interface ApiImportListDto {
  items: ApiImportDto[];
  page: number;
  page_size: number;
  total: number;
}

export interface ImportList {
  items: ImportItem[];
  page: number;
  pageSize: number;
  total: number;
}

export function toImportItem(dto: ApiImportDto): ImportItem {
  return {
    id: dto.id,
    source: dto.source,
    filename: dto.filename,
    account: dto.account,
    status: dto.status,
    counts: dto.counts,
    rowErrors: dto.row_errors,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
  };
}

export function toImportList(dto: ApiImportListDto): ImportList {
  if (Array.isArray(dto)) {
    return { items: dto.map(toImportItem), page: 1, pageSize: dto.length, total: dto.length };
  }
  return {
    items: dto.items.map(toImportItem),
    page: dto.page,
    pageSize: dto.page_size,
    total: dto.total,
  };
}

// --- Import analysis (dry run) -------------------------------------------

export type DuplicateReason = "in_file" | "existing";

export interface DuplicateFinding {
  row: number;
  reason: DuplicateReason;
  date: string;
  type: string;
  amount: string;
  category: string;
  note: string | null;
}

export interface ImportAnalysis {
  rows: number;
  valid: number;
  invalid: RowError[];
  duplicates: DuplicateFinding[];
  fresh: number;
}

export interface ApiAnalyzeDto {
  rows: number;
  valid: number;
  invalid: { row: number; field: string | null; message: string }[];
  duplicates: {
    row: number;
    reason: DuplicateReason;
    date: string;
    type: string;
    amount: string;
    category: string;
    note: string | null;
  }[];
  fresh: number;
}

export function toImportAnalysis(dto: ApiAnalyzeDto): ImportAnalysis {
  return {
    rows: dto.rows,
    valid: dto.valid,
    invalid: dto.invalid.map((error) => ({
      row: error.row,
      field: error.field,
      message: error.message,
    })),
    duplicates: dto.duplicates.map((finding) => ({ ...finding })),
    fresh: dto.fresh,
  };
}

// --- Bank links ---------------------------------------------------------

export interface BankProviderInfo {
  id: string;
  name: string;
  sandbox: boolean;
}

export interface BankLink {
  id: string;
  provider: string;
  account: { id: string; name: string; type: string; currency: string } | null;
  lastSyncedAt: string | null;
  createdAt: string;
  updatedAt: string;
  version: number;
}

export interface BankSyncResult {
  link: BankLink;
  importRecord: ImportItem | null;
  fetched: number;
  imported: number;
  skipped: number;
}

// --- Documents (GridFS) --------------------------------------------------

export interface DocumentItem {
  id: string;
  filename: string;
  contentType: "image/jpeg" | "image/png" | "application/pdf" | string;
  size: number;
  sha256: string;
  transactionId: string | null;
  /** User tags (Task 11), case preserved as typed. */
  tags: string[];
  /** Retention flag: keep this document for accounting (Task 11). */
  retention: boolean;
  uploadedAt: string;
  draft: ReceiptDraft | null;
}

export interface DocumentList {
  items: DocumentItem[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

// --- Receipt OCR (Sprint 6) ----------------------------------------------

/**
 * Pending (or confirmed) receipt draft (Phase 3). A draft freezes the parsed
 * scan fields on the receipt document itself — it is NOT a transaction until
 * the user confirms it, at which point transactionId is set.
 */
export interface ReceiptDraft {
  status: "pending" | "confirmed";
  amount: string;
  date: string | null;
  note: string | null;
  createdAt: string;
  transactionId: string | null;
  confirmedAt?: string | null;
}

export interface ReceiptScan {
  document: DocumentItem;
  status: "parsed" | "partial" | "unparsed";
  merchant: string | null;
  date: string | null;
  amount: string | null;
  /** VAT (TVA) amount extracted from the receipt, 3-decimal TND string. */
  vat: string | null;
  /** Integer VAT rate (7 / 13 / 19 %) when the receipt printed one. */
  vatRate: number | null;
  /** Overall scan confidence 0-100 (field extraction blended with OCR). */
  confidence: number;
  /** Tesseract mean word confidence 0-100 (null when unavailable). */
  ocrConfidence: number | null;
  text: string;
  scannedAt: string;
  matches: Transaction[];
}

// --- Expense reports (Sprint 6) -------------------------------------------

export interface ReportCategoryLine {
  categoryId: string | null;
  name: string;
  color: string;
  count: number;
  total: string;
  /** Share of the monthly total, 0..1 (4 decimals). */
  share: number;
}

export interface ExpenseReport {
  month: string;
  monthTitle: string;
  currency: string;
  period: { dateFrom: string; dateTo: string };
  total: string;
  count: number;
  categories: ReportCategoryLine[];
  generatedAt: string;
}

// --- Expense reports / notes de frais (Phase 7) -----------------------------

export type ExpenseReportStatus = "draft" | "submitted" | "approved" | "rejected";

/** One transaction referenced by a note de frais (detail view). */
export interface ExpenseReportLine {
  id: string;
  date: string | null;
  /** 3-decimal TND string; null when the transaction was deleted. */
  amount: string | null;
  note: string | null;
  category: string | null;
  categoryColor: string | null;
  missing: boolean;
}

export interface ExpenseReportItem {
  id: string;
  title: string;
  period: string | null;
  status: ExpenseReportStatus;
  transactionCount: number;
  /** Server-computed total, 3-decimal TND string. */
  total: string;
  createdAt: string;
  updatedAt: string;
  version: number;
  submittedAt: string | null;
  decidedAt: string | null;
  decidedBy: string | null;
  rejectionReason: string | null;
  /** Embedded lines in the detail view; null in list items. */
  transactions: ExpenseReportLine[] | null;
}

export interface ExpenseReportList {
  items: ExpenseReportItem[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

// --- Accounting (Sprint 7) --------------------------------------------------

export type LedgerAccountType = "asset" | "liability" | "equity" | "income" | "expense";

export interface LedgerAccount {
  id: string;
  code: string;
  name: string;
  type: LedgerAccountType;
}

export interface JournalLine {
  accountId: string;
  code: string;
  name: string;
  label: string | null;
  debit: string;
  credit: string;
  vatRate: number | null;
  vatAmount: string | null;
}

export interface JournalEntry {
  id: string;
  date: string;
  reference: string | null;
  note: string | null;
  lines: JournalLine[];
  total: string;
  /** Phase 6: id of the entry this one nullifies (set on a reversal). */
  reversalOf: string | null;
  /** Phase 6: id of the mirror entry that nullified this one. */
  reversedBy: string | null;
  createdAt: string;
  version: number;
}

export interface StatementLine {
  code: string;
  name: string;
  balance: string;
}

export interface BalanceSheet {
  month: string;
  monthTitle: string;
  currency: string;
  period: { dateFrom: string; dateTo: string };
  assets: StatementLine[];
  liabilities: StatementLine[];
  equity: StatementLine[];
  result: { income: string; expenses: string; net: string };
  totals: {
    assets: string;
    liabilities: string;
    equity: string;
    liabilitiesAndEquity: string;
  };
  balanced: boolean;
}

export interface IncomeStatement {
  year: number;
  currency: string;
  period: { dateFrom: string; dateTo: string };
  income: StatementLine[];
  expenses: StatementLine[];
  totals: { income: string; expenses: string; net: string };
}

export interface VatRateLine {
  rate: number;
  baseCollected: string;
  vatCollected: string;
  baseDeductible: string;
  vatDeductible: string;
}

export interface VatQuarterLine {
  quarter: number;
  collected: string;
  deductible: string;
  payable: string;
}

export interface VatSummary {
  year: number;
  currency: string;
  period: { dateFrom: string; dateTo: string };
  rates: VatRateLine[];
  quarters: VatQuarterLine[];
  totals: { collected: string; deductible: string; payable: string };
}

export interface TrialBalanceLine {
  id: string;
  code: string;
  name: string;
  type: string;
  debit: string;
  credit: string;
}

export interface TrialBalance {
  month: string;
  monthTitle: string;
  currency: string;
  period: { dateFrom: string; dateTo: string };
  items: TrialBalanceLine[];
  totals: { debit: string; credit: string };
  balanced: boolean;
}

export interface CashFlowMonth {
  month: string;
  monthTitle: string;
  inflow: string;
  outflow: string;
  net: string;
  closing: string;
}

export interface CashFlowForecast {
  month: string;
  monthTitle: string;
  method: string;
  netFlow: string;
  expectedClosing: string;
}

/** Phase 7 (F10): cash-flow of the cash/bank accounts + naive forecast. */
export interface CashFlow {
  month: string;
  monthTitle: string;
  currency: string;
  openingBalance: string;
  closingBalance: string;
  months: CashFlowMonth[];
  forecast: CashFlowForecast;
}

// --- Assets (Sprint 7) --------------------------------------------------------

export interface Asset {
  id: string;
  name: string;
  description: string | null;
  purchaseValue: string;
  salvageValue: string;
  purchaseDate: string;
  usefulYears: number;
  annualDepreciation: string;
  accumulatedDepreciation: string;
  bookValue: string;
  createdAt: string;
  version: number;
}

// --- Sprint 8 ----------------------------------------------------------------

/** One inbox notification (budget alerts for now). */
export interface Notification {
  id: string;
  type: string;
  title: string;
  body: string;
  data: Record<string, unknown>;
  readAt: string | null;
  createdAt: string;
}

export interface NotificationList {
  items: Notification[];
  unreadCount: number;
}

export interface NotificationSettings {
  budgetAlerts: boolean;
  weeklyReport: boolean;
  anomalyAlerts: boolean;
}

/** Financial assistant (Task 8): the five structured question types. */
export type AssistantQuestionType =
  "total_by_category" | "biggest_expense" | "budget_status" | "month_over_month" | "top_merchants";

/** One asked question (period applies to the three period questions). */
export interface AssistantAskRequest {
  type: AssistantQuestionType;
  period?: string;
}

/** One label/value row rendered under an assistant answer. */
export interface AssistantFigureRow {
  label: string;
  value: string;
}

/** Answer of POST /assistant/ask: a French sentence + the figures used. */
export interface AssistantAnswer {
  type: AssistantQuestionType;
  period: string | null;
  answer: string;
  figures: {
    period?: string;
    total?: string;
    currentTotal?: string;
    previousMonth?: string;
    previousTotal?: string;
    difference?: string;
    differencePercent?: string | null;
    categories?: AssistantCategoryFigure[];
    transaction?: AssistantTransactionFigure | null;
    budgets?: AssistantBudgetFigure[];
    merchants?: AssistantMerchantFigure[];
  };
}

/** total_by_category figures: one category bucket of the month. */
export interface AssistantCategoryFigure {
  categoryId: string | null;
  name: string;
  total: string;
  count: number;
}

/** biggest_expense figures: the located transaction (null when empty). */
export interface AssistantTransactionFigure {
  transactionId: string;
  amount: string;
  categoryId: string | null;
  categoryName: string;
  note: string | null;
  date: string;
}

/** budget_status figures: where one budget stands. */
export interface AssistantBudgetFigure {
  budgetId: string;
  categoryId: string | null;
  name: string;
  spent: string;
  limit: string;
  state: string;
}

/** top_merchants figures: one merchant (a normalized note) with its total. */
export interface AssistantMerchantFigure {
  label: string;
  total: string;
  count: number;
}

/** One bank branch / ATM with its distance from the user (demo catalog). */
export interface Branch {
  id: string;
  provider: string;
  name: string;
  type: "branch" | "atm";
  city: string;
  address: string;
  lat: number;
  lng: number;
  distanceKm: number;
}

export interface BranchList {
  origin: { lat: number; lng: number; radiusKm: number };
  items: Branch[];
  total: number;
}

/** One ML category suggestion for a note being typed. */
export interface MlSuggestion {
  categoryId: string;
  name: string;
  color: string;
  kind: string;
  confidence: number;
}

export interface MlSuggestResult {
  trained: boolean;
  samples: number;
  items: MlSuggestion[];
}

/** One flagged expense from GET /ml/anomalies (Phase 4). */
export interface MlAnomaly {
  transactionId: string;
  categoryId: string | null;
  categoryName: string | null;
  note: string | null;
  date: string;
  amount: string;
  median: string;
  sampleSize: number;
  zScore: number;
  severity: "medium" | "high";
}

export interface MlAnomaliesResult {
  windowDays: number;
  scanned: number;
  items: MlAnomaly[];
}

export type MlRecommendationKind =
  "budget_overrun_risk" | "recurring_expense" | "budget_suggestion" | "savings_hint";

/** One deterministic recommendation from GET /ml/recommendations. */
export interface MlRecommendation {
  kind: MlRecommendationKind;
  categoryId: string | null;
  categoryName: string | null;
  note: string | null;
  budget: string | null;
  spent: string | null;
  projection: string | null;
  amount: string | null;
  monthlyTotal: string | null;
  occurrences: number | null;
  monthsPresent: number | null;
}

export interface MlRecommendationsResult {
  items: MlRecommendation[];
}

/** One assignment made (or previewed) by POST /ml/auto-label. */
export interface AutoLabelItem {
  transactionId: string;
  note: string;
  type: TransactionType;
  date: string;
  categoryId: string;
  categoryName: string;
  confidence: number;
}

export interface AutoLabelResult {
  trained: boolean;
  candidates: number;
  labeled: number;
  skipped: number;
  averageConfidence: number | null;
  items: AutoLabelItem[];
}

export type SyncOp = "create" | "update" | "delete";

/** One queued offline mutation (wire format). */
export interface ApiSyncPushItemDto {
  op: SyncOp;
  client_id: string;
  transaction_id?: string;
  data?: Record<string, unknown>;
}

export interface ApiSyncPushResultDto {
  client_id: string;
  op: SyncOp;
  status: "applied" | "duplicate" | "noop" | "error";
  transaction?: unknown;
  error?: { status: number; code: string; message: string };
}

export interface ApiSyncPushResponseDto {
  applied: number;
  duplicates: number;
  noop: number;
  failed: number;
  results: ApiSyncPushResultDto[];
}

/** Client-side queue entry (persists across restarts). */
export interface OutboxEntry {
  clientId: string;
  op: SyncOp;
  transactionId: string | null;
  data: Record<string, unknown> | null;
  queuedAt: string;
  /** Failed push attempts so far (dropped after MAX_ATTEMPTS). */
  attempts?: number;
}

export interface SyncPullPage {
  items: Record<string, unknown>[];
  page: number;
  pageSize: number;
  total: number;
  since: string | null;
  serverTime: string;
}

/** Admin console: platform counters. */
export interface AdminStats {
  users: { total: number; active: number; admins: number; newLast30Days: number };
  transactions: number;
  budgets: number;
  imports: number;
  journalEntries: number;
  assets: number;
  auditEntries: number;
}

export interface AdminUser {
  id: string;
  email: string;
  fullName: string;
  role: "user" | "admin";
  isActive: boolean;
  createdAt: string;
  version: number;
  transactionCount: number;
}

export interface AdminUserPage {
  items: AdminUser[];
  page: number;
  pageSize: number;
  total: number;
}

export interface AdminAuditEntry {
  id: string;
  action: string;
  userId: string | null;
  ip: string | null;
  ts: string;
  details: Record<string, unknown>;
}

/** Section name -> number of exported documents (GET /users/me/export). */
export type ExportCounts = Record<string, number>;

/**
 * Full personal-data export (Phase 2). `sections` keeps the exported
 * collections (ids as strings, ISO dates, amounts as 3-decimal strings);
 * `raw` is the exact server JSON for the share sheet.
 */
export interface MyDataExport {
  exportedAt: string;
  counts: ExportCounts;
  sections: Record<string, unknown[]>;
  raw: string;
}

/** Result of the self-service account deletion. */
export interface AccountDeletionResult {
  deleted: boolean;
  userId: string;
  counts: ExportCounts;
}
