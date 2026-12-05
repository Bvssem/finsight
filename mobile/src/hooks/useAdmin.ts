/** TanStack Query hooks for the admin console (Sprint 8). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteAdminUser,
  fetchAdminAudit,
  fetchAdminStats,
  fetchAdminUsers,
  setAdminUserActive,
  setAdminUserRole,
} from "../api/admin";

export const ADMIN_KEYS = {
  stats: () => ["admin", "stats"] as const,
  users: (q: string) => ["admin", "users", q] as const,
  audit: (action: string) => ["admin", "audit", action] as const,
};

/** Platform counters. */
export function useAdminStats(enabled: boolean) {
  return useQuery({
    queryKey: ADMIN_KEYS.stats(),
    queryFn: () => fetchAdminStats(),
    enabled,
  });
}

/** Users with transaction counts (optional email/name search). */
export function useAdminUsers(q = "", enabled: boolean) {
  return useQuery({
    queryKey: ADMIN_KEYS.users(q),
    queryFn: () => fetchAdminUsers({ q, pageSize: 50 }),
    enabled,
  });
}

/** Read-only audit trail. */
export function useAdminAudit(action = "", enabled: boolean) {
  return useQuery({
    queryKey: ADMIN_KEYS.audit(action),
    queryFn: () => fetchAdminAudit({ action, pageSize: 50 }),
    enabled,
  });
}

export function useSetAdminUserRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: "user" | "admin" }) =>
      setAdminUserRole(userId, role),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
}

export function useSetAdminUserActive() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, isActive }: { userId: string; isActive: boolean }) =>
      setAdminUserActive(userId, isActive),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
}

/** Permanently deletes another user and their data (Phase 2; never self). */
export function useDeleteAdminUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => deleteAdminUser(userId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
}
