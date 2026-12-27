/** Notification center API calls (Sprint 8). */
import { apiGet, apiPost, apiPut } from "./client";
import type { NotificationList, NotificationSettings } from "./types";

interface ApiNotificationDto {
  id: string;
  type: string;
  title: string;
  body: string;
  data: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}

interface ApiNotificationListDto {
  items: ApiNotificationDto[];
  unread_count: number;
}

function toNotification(dto: ApiNotificationDto) {
  return {
    id: dto.id,
    type: dto.type,
    title: dto.title,
    body: dto.body,
    data: dto.data,
    readAt: dto.read_at,
    createdAt: dto.created_at,
  };
}

/** Lists the inbox (newest first) plus the unread counter for the badge. */
export function fetchNotifications(options: {
  unreadOnly?: boolean;
  limit?: number;
}): Promise<NotificationList> {
  const params = new URLSearchParams();
  if (options.unreadOnly) params.set("unread_only", "true");
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  const query = params.toString();
  return apiGet<ApiNotificationListDto>(`/api/v1/notifications${query ? `?${query}` : ""}`).then(
    (dto) => ({
      items: dto.items.map(toNotification),
      unreadCount: dto.unread_count,
    }),
  );
}

/** Marks one notification as read (idempotent). */
export function markNotificationRead(id: string): Promise<void> {
  return apiPost<void>(`/api/v1/notifications/${id}/read`);
}

/** Marks every unread notification as read. */
export function markAllNotificationsRead(): Promise<{ markedRead: number }> {
  return apiPost<{ marked_read: number }>("/api/v1/notifications/read-all").then((dto) => ({
    markedRead: dto.marked_read,
  }));
}

/** Fetches the notification preferences (defaults when never customized). */
export function fetchNotificationSettings(): Promise<NotificationSettings> {
  return apiGet<ApiNotificationSettingsDto>("/api/v1/notifications/settings").then((dto) => ({
    budgetAlerts: dto.budget_alerts,
    weeklyReport: dto.weekly_report,
    anomalyAlerts: dto.anomaly_alerts,
  }));
}

/** Updates the notification preferences (partial). */
export function updateNotificationSettings(
  changes: Partial<NotificationSettings>,
): Promise<NotificationSettings> {
  return apiPut<ApiNotificationSettingsDto>("/api/v1/notifications/settings", {
    ...(changes.budgetAlerts !== undefined ? { budget_alerts: changes.budgetAlerts } : {}),
    ...(changes.weeklyReport !== undefined ? { weekly_report: changes.weeklyReport } : {}),
    ...(changes.anomalyAlerts !== undefined ? { anomaly_alerts: changes.anomalyAlerts } : {}),
  }).then((dto) => ({
    budgetAlerts: dto.budget_alerts,
    weeklyReport: dto.weekly_report,
    anomalyAlerts: dto.anomaly_alerts,
  }));
}

interface ApiNotificationSettingsDto {
  budget_alerts: boolean;
  weekly_report: boolean;
  anomaly_alerts: boolean;
}
