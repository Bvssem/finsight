/** Admin console API calls (Sprint 8; requires the admin role). */
import { apiDelete, apiGet, apiPost } from "./client";
import type { AdminAuditEntry, AdminStats, AdminUserPage } from "./types";

interface ApiAdminUserDto {
  id: string;
  email: string;
  full_name: string;
  role: "user" | "admin";
  is_active: boolean;
  created_at: string;
  version: number;
  transaction_count: number;
}

interface ApiAdminUserPageDto {
  items: ApiAdminUserDto[];
  page: number;
  page_size: number;
  total: number;
}

interface ApiAdminAuditEntryDto {
  id: string;
  action: string;
  user_id: string | null;
  ip: string | null;
  ts: string;
  details: Record<string, unknown>;
}

interface ApiAdminAuditPageDto {
  items: ApiAdminAuditEntryDto[];
  page: number;
  page_size: number;
  total: number;
}

/** Platform-wide counters (users, transactions, budgets, audit...). */
export function fetchAdminStats(): Promise<AdminStats> {
  return apiGet<{
    users: { total: number; active: number; admins: number; new_last_30_days: number };
    transactions: number;
    budgets: number;
    imports: number;
    journal_entries: number;
    assets: number;
    audit_entries: number;
  }>("api/v1/admin/stats").then((dto) => ({
    users: {
      total: dto.users.total,
      active: dto.users.active,
      admins: dto.users.admins,
      newLast30Days: dto.users.new_last_30_days,
    },
    transactions: dto.transactions,
    budgets: dto.budgets,
    imports: dto.imports,
    journalEntries: dto.journal_entries,
    assets: dto.assets,
    auditEntries: dto.audit_entries,
  }));
}

/** Users, newest registration first, with transaction counts. */
export function fetchAdminUsers(options: { page?: number; pageSize?: number; q?: string }) {
  const params = new URLSearchParams();
  if (options.page !== undefined) params.set("page", String(options.page));
  if (options.pageSize !== undefined) params.set("page_size", String(options.pageSize));
  if (options.q !== undefined && options.q !== "") params.set("q", options.q);

  return apiGet<ApiAdminUserPageDto>(`api/v1/admin/users?${params.toString()}`).then(
    (dto): AdminUserPage => ({
      items: dto.items.map((item) => ({
        id: item.id,
        email: item.email,
        fullName: item.full_name,
        role: item.role,
        isActive: item.is_active,
        createdAt: item.created_at,
        version: item.version,
        transactionCount: item.transaction_count,
      })),
      page: dto.page,
      pageSize: dto.page_size,
      total: dto.total,
    }),
  );
}

/** Promotes or demotes one user (an admin cannot target themselves). */
export function setAdminUserRole(userId: string, role: "user" | "admin"): Promise<void> {
  return apiPost<void>(`api/v1/admin/users/${userId}/role`, { role });
}

/** Disables an account (revokes its sessions) or re-enables it. */
export function setAdminUserActive(userId: string, isActive: boolean): Promise<void> {
  return apiPost<void>(`api/v1/admin/users/${userId}/${isActive ? "enable" : "disable"}`);
}

/**
 * Permanently deletes a user and all their data (Phase 2). The server
 * refuses self-deletion; the cascade and per-collection counts are shared
 * with the self-service route.
 */
export function deleteAdminUser(userId: string): Promise<void> {
  return apiDelete<void>(`api/v1/admin/users/${userId}`);
}

/** Read-only paginated audit trail (newest first). */
export function fetchAdminAudit(options: { page?: number; pageSize?: number; action?: string }) {
  const params = new URLSearchParams();
  if (options.page !== undefined) params.set("page", String(options.page));
  if (options.pageSize !== undefined) params.set("page_size", String(options.pageSize));
  if (options.action !== undefined && options.action !== "") {
    params.set("action", options.action);
  }

  return apiGet<ApiAdminAuditPageDto>(`api/v1/admin/audit?${params.toString()}`).then((dto) => ({
    items: dto.items.map((item): AdminAuditEntry => ({
      id: item.id,
      action: item.action,
      userId: item.user_id,
      ip: item.ip,
      ts: item.ts,
      details: item.details,
    })),
    page: dto.page,
    pageSize: dto.page_size,
    total: dto.total,
  }));
}
