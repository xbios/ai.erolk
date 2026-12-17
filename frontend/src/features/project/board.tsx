import { useState } from "react";
import {
  type InfiniteData,
  useInfiniteQuery,
  useIsFetching,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { Flag, ListChecks, Lock, MessageSquare, Plus, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../../components/ui/button";
import { LoadMore } from "../../components/ui/load-more";
import { Avatar, Skeleton } from "../../components/ui/misc";
import { IncidentBadge, LabelChip } from "../../components/badges";
import { api } from "../../lib/api";
import { suggestsPostmortem, useCreatePostmortem } from "../../lib/postmortem";
import { queryKeys } from "../../lib/query";
import type { Page, Task, TaskStatus } from "../../lib/types";
import {
  PRIORITY_META,
  STATUS_META,
  TASK_STATUSES,
  cn,
  errorMessage,
  flattenPages,
  formatDate,
  formatDateTime,
  formatDueDate,
  taskCode,
} from "../../lib/utils";

function TaskCard({
  task,
  projectKey,
  onOpen,
  onDragStart,
}: {
  task: Task;
  projectKey: string;
  onOpen: (task: Task) => void;
  onDragStart: (task: Task) => void;
}) {
  const due = formatDueDate(task.due_date);
  const priority = PRIORITY_META[task.priority];
  const checklistDone = task.checklist.filter((item) => item.is_done).length;

  return (
    <article
      draggable
      onDragStart={() => onDragStart(task)}
      onClick={() => onOpen(task)}
      className="group cursor-pointer rounded-lg border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/50 transition hover:border-indigo-200 hover:shadow-md hover:shadow-indigo-100/50 active:cursor-grabbing"
    >
      <div className="mb-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-400">
        <span className="font-mono font-medium tabular-nums">{taskCode(projectKey, task.number)}</span>
        <time dateTime={task.created_at} title={`İstem zamanı: ${formatDateTime(task.created_at)}`}>
          {formatDate(task.created_at, "d MMM HH:mm")}
        </time>
      </div>

      {task.incident_service || task.labels.length > 0 ? (
        <div className="mb-2 flex flex-wrap gap-1">
          {task.incident_service ? <IncidentBadge service={task.incident_service} /> : null}
          {task.labels.slice(0, 3).map((label) => (
            <LabelChip key={label.id} label={label} />
          ))}
        </div>
      ) : null}

      <h4 className="text-[13px] font-medium leading-snug text-slate-800 group-hover:text-slate-900">
        {task.title}
      </h4>

      <div className="mt-2.5 flex items-center gap-1.5">
        <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", priority.dot)} title={priority.label} />
        <span className="text-[10px] font-medium uppercase tracking-wide text-slate-400">
          {priority.label}
        </span>

        <div className="ml-auto flex items-center gap-1.5">
          {task.checklist.length > 0 ? (
            <span
              className="flex items-center gap-0.5 text-[10px] text-slate-400"
              title={`Checklist: ${checklistDone}/${task.checklist.length}`}
            >
              <ListChecks className="h-3 w-3" />
              {checklistDone}/{task.checklist.length}
            </span>
          ) : null}

          {task.milestone ? (
            <span
              className="flex items-center gap-0.5 text-[10px] font-medium text-indigo-500"
              title={`Milestone: ${task.milestone.title}`}
            >
              <Flag className="h-3 w-3" />
            </span>
          ) : null}

          {task.is_blocked ? (
            <span
              className="flex items-center gap-0.5 text-[10px] font-medium text-amber-600"
              title={`Engel: ${task.blocked_by
                .filter((blocker) => blocker.status !== "done")
                .map((blocker) => `${taskCode(projectKey, blocker.number)} ${blocker.title}`)
                .join(", ")}`}
            >
              <Lock className="h-3 w-3" />
              engel
            </span>
          ) : null}

          {due ? (
            <span
              className={cn(
                "text-[10px] font-medium",
                due.tone === "overdue"
                  ? "text-rose-600"
                  : due.tone === "today"
                    ? "text-amber-600"
                    : "text-slate-400",
              )}
            >
              {due.text}
            </span>
          ) : null}

          {task.comment_count > 0 ? (
            <span className="flex items-center gap-0.5 text-[10px] text-slate-400">
              <MessageSquare className="h-3 w-3" />
              {task.comment_count}
            </span>
          ) : null}

          {task.assignee ? <Avatar name={task.assignee.full_name} size="xs" /> : null}
        </div>
      </div>
    </article>
  );
}

type ColumnData = InfiniteData<Page<Task>, string | null>;

/** Kolon başına yüklenen sayfa boyutu. */
const COLUMN_PAGE_SIZE = 50;

function BoardColumn({
  projectId,
  projectKey,
  status,
  isOver,
  onOpenTask,
  onCreateTask,
  onDragStart,
  onDragOver,
  onDragLeave,
  onDrop,
}: {
  projectId: number;
  projectKey: string;
  status: TaskStatus;
  isOver: boolean;
  onOpenTask: (task: Task) => void;
  onCreateTask: (status: TaskStatus) => void;
  onDragStart: (task: Task) => void;
  onDragOver: () => void;
  onDragLeave: () => void;
  onDrop: () => void;
}) {
  const meta = STATUS_META[status];
  const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: queryKeys.taskColumn(projectId, status),
    queryFn: ({ pageParam }) =>
      api.tasks.list(projectId, { status, limit: COLUMN_PAGE_SIZE, cursor: pageParam }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
  const tasks = flattenPages(data?.pages);
  // `total` yalnızca ilk sayfada döner; yoksa yüklenen kadarını göster.
  const total = data?.pages[0]?.total ?? tasks.length;

  return (
    <section
      onDragOver={(event) => {
        event.preventDefault();
        onDragOver();
      }}
      onDragLeave={onDragLeave}
      onDrop={(event) => {
        event.preventDefault();
        onDrop();
      }}
      className={cn(
        "flex h-[calc(100vh-20rem)] min-h-72 w-72 shrink-0 flex-col rounded-xl border border-transparent bg-slate-100/70 transition-colors",
        isOver && "border-indigo-300 bg-indigo-50/60",
      )}
    >
      <header className="flex items-center gap-2 px-3 py-2.5">
        <span className={cn("h-2 w-2 rounded-full", meta.dot)} />
        <h3 className="text-xs font-semibold text-slate-700">{meta.label}</h3>
        <span
          className="rounded-full bg-white px-1.5 py-0.5 text-[10px] font-medium tabular-nums text-slate-500"
          title={
            tasks.length < total ? `${tasks.length} / ${total} görev yüklendi` : `${total} görev`
          }
        >
          {total.toLocaleString("tr-TR")}
        </span>
        <button
          type="button"
          onClick={() => onCreateTask(status)}
          className="ml-auto rounded-md p-1 text-slate-400 transition-colors hover:bg-white hover:text-indigo-600"
          title={`${meta.label} kolonuna görev ekle`}
        >
          <Plus className="h-4 w-4" />
        </button>
      </header>

      <div className="scrollbar-thin flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-2 pb-3">
        {isLoading ? (
          <>
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </>
        ) : (
          tasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              projectKey={projectKey}
              onOpen={onOpenTask}
              onDragStart={onDragStart}
            />
          ))
        )}

        {!isLoading && tasks.length === 0 ? (
          <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-slate-300/70 py-6 text-[11px] text-slate-400">
            Görev yok
          </div>
        ) : null}

        <LoadMore
          hasMore={hasNextPage}
          loading={isFetchingNextPage}
          onLoad={() => void fetchNextPage()}
          remaining={total - tasks.length}
        />
      </div>
    </section>
  );
}

/** Kolon önbelleğini günceller: ilk sayfanın `total`'ı ve sayfa öğeleri. */
function updateColumn(
  data: ColumnData | undefined,
  change: (pages: Page<Task>[]) => Page<Task>[],
  totalDelta: number,
): ColumnData | undefined {
  if (!data) return data;
  const pages = change(data.pages).map((page, index) =>
    index === 0 && page.total !== null ? { ...page, total: page.total + totalDelta } : page,
  );
  return { ...data, pages };
}

export function BoardView({
  projectId,
  projectKey,
  onOpenTask,
  onCreateTask,
}: {
  projectId: number;
  projectKey: string;
  onOpenTask: (task: Task) => void;
  onCreateTask: (status: TaskStatus) => void;
}) {
  const queryClient = useQueryClient();
  const [dragging, setDragging] = useState<Task | null>(null);
  const [overColumn, setOverColumn] = useState<TaskStatus | null>(null);
  const isFetching = useIsFetching({ queryKey: ["tasks", projectId] }) > 0;
  const postmortem = useCreatePostmortem(projectId);

  const move = useMutation({
    mutationFn: ({ task, status }: { task: Task; status: TaskStatus }) =>
      api.tasks.move(task.id, { status, position: 999 }),
    onMutate: async ({ task, status }) => {
      const sourceKey = queryKeys.taskColumn(projectId, task.status);
      const targetKey = queryKeys.taskColumn(projectId, status);
      await Promise.all([
        queryClient.cancelQueries({ queryKey: sourceKey }),
        queryClient.cancelQueries({ queryKey: targetKey }),
      ]);
      const previousSource = queryClient.getQueryData<ColumnData>(sourceKey);
      const previousTarget = queryClient.getQueryData<ColumnData>(targetKey);

      queryClient.setQueryData<ColumnData>(sourceKey, (data) =>
        updateColumn(
          data,
          (pages) =>
            pages.map((page) => ({
              ...page,
              items: page.items.filter((item) => item.id !== task.id),
            })),
          -1,
        ),
      );

      // Görev kolonun sonuna gider (position: 999). Kolonun tamamı yüklüyse sona eklenir;
      // değilse yalnızca sayaç artar, kart sayfalar yüklendikçe yerinde görünür.
      const moved: Task = {
        ...task,
        status,
        completed_at: status === "done" ? new Date().toISOString() : task.completed_at,
      };
      queryClient.setQueryData<ColumnData>(targetKey, (data) =>
        updateColumn(
          data,
          (pages) => {
            const last = pages.at(-1);
            if (!last || last.next_cursor !== null) return pages;
            return [...pages.slice(0, -1), { ...last, items: [...last.items, moved] }];
          },
          1,
        ),
      );
      return { sourceKey, targetKey, previousSource, previousTarget };
    },
    onSuccess: (updated, { status }) => {
      // Olay görevi kapanınca postmortem önerilir (zorunlu değil).
      if (status === "done" && suggestsPostmortem(updated)) {
        toast("Olay görevi kapandı", {
          description: "Kök nedeni ve aksiyonları kayda geçirmek için postmortem notu önerilir.",
          duration: 10000,
          action: {
            label: "Postmortem oluştur",
            onClick: () => postmortem.mutate(updated.id),
          },
        });
      }
    },
    onError: (error, _variables, context) => {
      if (context) {
        queryClient.setQueryData(context.sourceKey, context.previousSource);
        queryClient.setQueryData(context.targetKey, context.previousTarget);
      }
      toast.error(errorMessage(error));
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    },
  });

  function handleDrop(status: TaskStatus) {
    if (dragging && dragging.status !== status) {
      move.mutate({ task: dragging, status });
    }
    setDragging(null);
    setOverColumn(null);
  }

  async function handleRefresh() {
    try {
      await queryClient.refetchQueries({ queryKey: ["tasks", projectId] }, { throwOnError: true });
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <Button
          size="sm"
          variant="secondary"
          icon={<RefreshCw className={cn("h-3.5 w-3.5", isFetching && "animate-spin")} />}
          disabled={isFetching}
          onClick={() => void handleRefresh()}
          aria-label="Panoyu yenile"
          title="Panoyu yenile"
        >
          Yenile
        </Button>
      </div>
      <div className="flex gap-4 overflow-x-auto pb-4">
        {TASK_STATUSES.map((status) => (
          <BoardColumn
            key={status}
            projectId={projectId}
            projectKey={projectKey}
            status={status}
            isOver={overColumn === status}
            onOpenTask={onOpenTask}
            onCreateTask={onCreateTask}
            onDragStart={setDragging}
            onDragOver={() => setOverColumn(status)}
            onDragLeave={() => setOverColumn((current) => (current === status ? null : current))}
            onDrop={() => handleDrop(status)}
          />
        ))}
      </div>
    </div>
  );
}
