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
  note: string | null;
  date: string;
  created_at: string;
  version: number;
}

/** camelCase application-side transaction model. */
export interface Transaction {
  id: string;
  type: TransactionType;
  amount: string;
  currency: string;
  category: Category | null;
  note: string | null;
  date: string;
  createdAt: string;
  version: number;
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
    note: dto.note,
    date: dto.date,
    createdAt: dto.created_at,
    version: dto.version,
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
