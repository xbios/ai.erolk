import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Flag, ListChecks, Lock, MessageSquare, Plus, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../../components/ui/button";
import { Avatar, Skeleton } from "../../components/ui/misc";
import { LabelChip } from "../../components/badges";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Task, TaskStatus } from "../../lib/types";
import {
  PRIORITY_META,
  STATUS_META,
  TASK_STATUSES,
  cn,
  errorMessage,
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
  onDragStart: (taskId: number) => void;
}) {
  const due = formatDueDate(task.due_date);
  const priority = PRIORITY_META[task.priority];
  const checklistDone = task.checklist.filter((item) => item.is_done).length;

  return (
    <article
      draggable
      onDragStart={() => onDragStart(task.id)}
      onClick={() => onOpen(task)}
      className="group cursor-pointer rounded-lg border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/50 transition hover:border-indigo-200 hover:shadow-md hover:shadow-indigo-100/50 active:cursor-grabbing"
    >
      <div className="mb-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-400">
        <span className="font-mono font-medium tabular-nums">{taskCode(projectKey, task.number)}</span>
        <time dateTime={task.created_at} title={`İstem zamanı: ${formatDateTime(task.created_at)}`}>
          {formatDate(task.created_at, "d MMM HH:mm")}
        </time>
      </div>

      {task.labels.length > 0 ? (
        <div className="mb-2 flex flex-wrap gap-1">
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
  const [draggingId, setDraggingId] = useState<number | null>(null);
  const [overColumn, setOverColumn] = useState<TaskStatus | null>(null);

  const { data: tasks = [], isLoading, isFetching, refetch } = useQuery({
    queryKey: queryKeys.tasks(projectId),
    queryFn: () => api.tasks.list(projectId),
  });

  const move = useMutation({
    mutationFn: ({ taskId, status }: { taskId: number; status: TaskStatus }) =>
      api.tasks.move(taskId, { status, position: 999 }),
    onMutate: async ({ taskId, status }) => {
      await queryClient.cancelQueries({ queryKey: queryKeys.tasks(projectId) });
      const previous = queryClient.getQueryData<Task[]>(queryKeys.tasks(projectId));
      if (previous) {
        queryClient.setQueryData<Task[]>(
          queryKeys.tasks(projectId),
          previous.map((task) =>
            task.id === taskId
              ? {
                  ...task,
                  status,
                  completed_at:
                    status === "done" ? new Date().toISOString() : task.completed_at,
                }
              : task,
          ),
        );
      }
      return { previous };
    },
    onError: (error, _variables, context) => {
      if (context?.previous) {
        queryClient.setQueryData(queryKeys.tasks(projectId), context.previous);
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
    if (draggingId !== null) {
      const task = tasks.find((item) => item.id === draggingId);
      if (task && task.status !== status) {
        move.mutate({ taskId: draggingId, status });
      }
    }
    setDraggingId(null);
    setOverColumn(null);
  }

  async function handleRefresh() {
    const result = await refetch();
    if (result.isError) toast.error(errorMessage(result.error));
  }

  if (isLoading) {
    return (
      <div className="flex gap-4 overflow-x-auto pb-4">
        {TASK_STATUSES.map((status) => (
          <div key={status} className="w-72 shrink-0 space-y-2">
            <Skeleton className="h-9" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
        ))}
      </div>
    );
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
        {TASK_STATUSES.map((status) => {
          const columnTasks = tasks
            .filter((task) => task.status === status)
            .sort((a, b) => a.position - b.position);
          const meta = STATUS_META[status];
          const isOver = overColumn === status;

          return (
            <section
              key={status}
              onDragOver={(event) => {
                event.preventDefault();
                setOverColumn(status);
              }}
              onDragLeave={() => setOverColumn((current) => (current === status ? null : current))}
              onDrop={(event) => {
                event.preventDefault();
                handleDrop(status);
              }}
              className={cn(
                "flex h-[calc(100vh-20rem)] min-h-72 w-72 shrink-0 flex-col rounded-xl border border-transparent bg-slate-100/70 transition-colors",
                isOver && "border-indigo-300 bg-indigo-50/60",
              )}
            >
              <header className="flex items-center gap-2 px-3 py-2.5">
                <span className={cn("h-2 w-2 rounded-full", meta.dot)} />
                <h3 className="text-xs font-semibold text-slate-700">{meta.label}</h3>
                <span className="rounded-full bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                  {columnTasks.length}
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
                {columnTasks.map((task) => (
                  <TaskCard
                    key={task.id}
                    task={task}
                    projectKey={projectKey}
                    onOpen={onOpenTask}
                    onDragStart={(id) => setDraggingId(id)}
                  />
                ))}

                {columnTasks.length === 0 ? (
                  <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-slate-300/70 py-6 text-[11px] text-slate-400">
                    Görev yok
                  </div>
                ) : null}
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
