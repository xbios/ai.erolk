import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AtSign,
  Bell,
  CheckCheck,
  MessageSquare,
  Scale,
  UserCheck,
} from "lucide-react";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import type { AppNotification, NotificationType } from "../lib/types";
import { cn, formatRelative } from "../lib/utils";
import { Spinner } from "./ui/misc";

const ICONS: Record<NotificationType, React.ElementType> = {
  mention: AtSign,
  assigned: UserCheck,
  comment: MessageSquare,
  service_down: Activity,
  service_recovered: Activity,
  decision: Scale,
};

const TONES: Record<NotificationType, string> = {
  mention: "bg-violet-50 text-violet-600",
  assigned: "bg-sky-50 text-sky-600",
  comment: "bg-indigo-50 text-indigo-600",
  service_down: "bg-rose-50 text-rose-600",
  service_recovered: "bg-emerald-50 text-emerald-600",
  decision: "bg-teal-50 text-teal-600",
};

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: unread } = useQuery({
    queryKey: queryKeys.unreadNotifications,
    queryFn: () => api.notifications.unreadCount(),
    refetchInterval: 30_000,
  });

  const { data: items = [], isLoading } = useQuery({
    queryKey: queryKeys.notifications,
    queryFn: () => api.notifications.list({ limit: 20 }),
    // Zil yalnızca son 20 bildirimi gösterir; liste sayfalı olsa da ilk sayfa yeterli.
    select: (page) => page.items,
    enabled: open,
    refetchInterval: open ? 30_000 : false,
  });

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.notifications });
    void queryClient.invalidateQueries({ queryKey: queryKeys.unreadNotifications });
  }

  const markRead = useMutation({
    mutationFn: (id: number) => api.notifications.markRead(id),
    onSuccess: invalidate,
  });

  const markAll = useMutation({
    mutationFn: () => api.notifications.markAllRead(),
    onSuccess: invalidate,
  });

  const unreadCount = unread?.count ?? 0;

  function openNotification(item: AppNotification) {
    if (!item.is_read) markRead.mutate(item.id);
    setOpen(false);
    const query = item.task_id
      ? `?task=${item.task_id}`
      : item.type === "decision"
        ? "?tab=decisions"
        : "";
    navigate(`/projects/${item.project_id}${query}`);
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        className="relative rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-700"
        aria-label="Bildirimler"
        title="Bildirimler"
      >
        <Bell className="h-5 w-5" />
        {unreadCount > 0 ? (
          <span className="absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-semibold text-white ring-2 ring-white">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} aria-hidden="true" />
          <div className="absolute right-0 z-40 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl shadow-slate-900/10">
            <header className="flex items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/70 px-3.5 py-2.5">
              <p className="text-xs font-semibold text-slate-700">Bildirimler</p>
              {unreadCount > 0 ? (
                <button
                  type="button"
                  onClick={() => markAll.mutate()}
                  disabled={markAll.isPending}
                  className="flex items-center gap-1 text-[11px] font-medium text-indigo-600 transition-colors hover:text-indigo-700 disabled:opacity-60"
                >
                  <CheckCheck className="h-3.5 w-3.5" />
                  Tümünü okundu işaretle
                </button>
              ) : null}
            </header>

            <div className="max-h-96 overflow-y-auto">
              {isLoading ? (
                <div className="flex items-center justify-center py-10">
                  <Spinner />
                </div>
              ) : items.length === 0 ? (
                <div className="px-4 py-10 text-center">
                  <Bell className="mx-auto h-5 w-5 text-slate-300" />
                  <p className="mt-2 text-xs font-medium text-slate-600">Bildirim yok</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Bahsedilme, görev ataması ve servis uyarıları burada görünür.
                  </p>
                </div>
              ) : (
                items.map((item) => {
                  const Icon = ICONS[item.type] ?? MessageSquare;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => openNotification(item)}
                      className={cn(
                        "flex w-full gap-2.5 border-b border-slate-50 px-3.5 py-2.5 text-left transition-colors last:border-b-0 hover:bg-slate-50",
                        !item.is_read && "bg-indigo-50/40",
                      )}
                    >
                      <span
                        className={cn(
                          "mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full",
                          TONES[item.type] ?? TONES.comment,
                        )}
                      >
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[11px] leading-relaxed text-slate-700">
                          {item.message}
                        </span>
                        <span className="mt-0.5 block text-[10px] text-slate-400">
                          {formatRelative(item.created_at)}
                        </span>
                      </span>
                      {!item.is_read ? (
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
                      ) : null}
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
