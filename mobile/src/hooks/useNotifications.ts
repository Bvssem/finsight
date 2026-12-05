/** TanStack Query hooks for the notification center (Sprint 8). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchNotificationSettings,
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  updateNotificationSettings,
} from "../api/notifications";
import type { NotificationSettings } from "../api/types";

export const NOTIFICATION_KEYS = {
  all: ["notifications"] as const,
  list: () => ["notifications", "list"] as const,
  settings: () => ["notifications", "settings"] as const,
};

/** The inbox (newest first) + unread badge count. */
export function useNotifications(unreadOnly = false, limit = 50) {
  return useQuery({
    queryKey: [...NOTIFICATION_KEYS.list(), unreadOnly, limit],
    queryFn: () => fetchNotifications({ unreadOnly, limit }),
  });
}

/** The notification preferences. */
export function useNotificationSettings() {
  return useQuery({
    queryKey: NOTIFICATION_KEYS.settings(),
    queryFn: () => fetchNotificationSettings(),
  });
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => markNotificationRead(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: NOTIFICATION_KEYS.all });
    },
  });
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => markAllNotificationsRead(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: NOTIFICATION_KEYS.all });
    },
  });
}

export function useUpdateNotificationSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<NotificationSettings>) => updateNotificationSettings(changes),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: NOTIFICATION_KEYS.settings() });
    },
  });
}
