import { useEffect, useMemo, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { MessageSquare, Search, SlidersHorizontal } from "lucide-react";
import { LoadMore } from "../../components/ui/load-more";
import { Avatar, EmptyState, Skeleton } from "../../components/ui/misc";
import { Input, Select } from "../../components/ui/form";
import { IncidentBadge, PriorityBadge, StatusBadge } from "../../components/badges";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Task, TaskPriority, TaskStatus } from "../../lib/types";
import {
  PRIORITY_META,
  STATUS_META,
  TASK_PRIORITIES,
  TASK_STATUSES,
  cn,
  flattenPages,
  formatDate,
  formatDateTime,
  formatDueDate,
  taskCode,
} from "../../lib/utils";

export function TaskListView({
  projectId,
  projectKey,
  onOpenTask,
}: {
  projectId: number;
  projectKey: string;
  onOpenTask: (task: Task) => void;
}) {
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [status, setStatus] = useState<TaskStatus | "">("");
  const [priority, setPriority] = useState<TaskPriority | "">("");

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  const filters = useMemo(
    () => ({
      q: debouncedSearch || undefined,
      status: status || undefined,
      priority: priority || undefined,
    }),
    [debouncedSearch, status, priority],
  );

  const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: queryKeys.tasks(projectId, { ...filters, view: "list" }),
    queryFn: ({ pageParam }) =>
      api.tasks.list(projectId, { ...filters, limit: 50, cursor: pageParam }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
  const tasks = flattenPages(data?.pages);
  // `total` yalnızca ilk sayfada döner (imleçsiz istek).
  const total = data?.pages[0]?.total ?? tasks.length;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-52 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Görev ara..."
            className="pl-9"
          />
        </div>

        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-slate-400" />
          <Select
            value={status}
            onChange={(event) => setStatus(event.target.value as TaskStatus | "")}
            className="w-40"
          >
            <option value="">Tüm durumlar</option>
            {TASK_STATUSES.map((item) => (
              <option key={item} value={item}>
                {STATUS_META[item].label}
              </option>
            ))}
          </Select>

          <Select
            value={priority}
            onChange={(event) => setPriority(event.target.value as TaskPriority | "")}
            className="w-36"
          >
            <option value="">Tüm öncelikler</option>
            {TASK_PRIORITIES.map((item) => (
              <option key={item} value={item}>
                {PRIORITY_META[item].label}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="hidden items-center gap-3 border-b border-slate-100 bg-slate-50/80 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400 md:flex">
          <span className="w-20">No</span>
          <span className="flex-1">Görev</span>
          <span className="w-28">İstem zamanı</span>
          <span className="w-28">Durum</span>
          <span className="w-24">Öncelik</span>
          <span className="w-32">Atanan</span>
          <span className="w-24">Teslim</span>
          <span className="w-12 text-right">Yorum</span>
        </div>

        {isLoading ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3].map((index) => (
              <Skeleton key={index} className="h-11" />
            ))}
          </div>
        ) : tasks.length === 0 ? (
          <EmptyState
            title="Görev bulunamadı"
            description="Filtreleri değiştirin veya yeni bir görev oluşturun."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {tasks.map((task) => {
              const due = formatDueDate(task.due_date);
              return (
                <li key={task.id}>
                  <button
                    type="button"
                    onClick={() => onOpenTask(task)}
                    className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50"
                  >
                    <span className="w-20 shrink-0 truncate font-mono text-[11px] font-medium tabular-nums text-slate-400">
                      {taskCode(projectKey, task.number)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex min-w-0 items-center gap-2">
                        <p className="truncate text-[13px] font-medium text-slate-800">
                          {task.title}
                        </p>
                        {task.incident_service ? (
                          <span className="hidden shrink-0 sm:inline-flex">
                            <IncidentBadge service={task.incident_service} />
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-0.5 flex items-center gap-1.5 md:hidden">
                        <StatusBadge status={task.status} />
                        <PriorityBadge priority={task.priority} />
                      </div>
                    </div>

                    <time
                      dateTime={task.created_at}
                      title={formatDateTime(task.created_at)}
                      className="hidden w-28 text-[11px] tabular-nums text-slate-500 md:block"
                    >
                      {formatDate(task.created_at, "d MMM yyyy HH:mm")}
                    </time>

                    <span className="hidden w-28 md:block">
                      <StatusBadge status={task.status} />
                    </span>
                    <span className="hidden w-24 md:block">
                      <PriorityBadge priority={task.priority} />
                    </span>

                    <span className="hidden w-32 items-center gap-2 md:flex">
                      {task.assignee ? (
                        <>
                          <Avatar name={task.assignee.full_name} size="xs" />
                          <span className="truncate text-xs text-slate-600">
                            {task.assignee.full_name}
                          </span>
                        </>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </span>

                    <span
                      className={cn(
                        "hidden w-24 text-[11px] font-medium md:block",
                        due?.tone === "overdue"
                          ? "text-rose-600"
                          : due?.tone === "today"
                            ? "text-amber-600"
                            : "text-slate-500",
                      )}
                    >
                      {due?.text ?? "—"}
                    </span>

                    <span className="hidden w-12 items-center justify-end gap-1 text-[11px] text-slate-400 md:flex">
                      <MessageSquare className="h-3.5 w-3.5" />
                      {task.comment_count}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        <LoadMore
          className="rounded-none border-t border-slate-100"
          hasMore={hasNextPage}
          loading={isFetchingNextPage}
          onLoad={() => void fetchNextPage()}
          remaining={total - tasks.length}
        />
      </div>

      <p className="text-[11px] text-slate-400">
        {tasks.length === total
          ? `${total.toLocaleString("tr-TR")} görev listeleniyor`
          : `${tasks.length.toLocaleString("tr-TR")} / ${total.toLocaleString("tr-TR")} görev gösteriliyor`}
      </p>
    </div>
  );
}
