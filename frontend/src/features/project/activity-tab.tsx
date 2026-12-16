import { useInfiniteQuery } from "@tanstack/react-query";
import {
  Activity as ActivityIcon,
  ArrowRightLeft,
  FileText,
  Flag,
  FolderPlus,
  Link2,
  Lock,
  MessageSquare,
  Plus,
  Radio,
  Rocket,
  Trash2,
  UserPlus,
} from "lucide-react";
import { Card } from "../../components/ui/card";
import { LoadMore } from "../../components/ui/load-more";
import { EmptyState, Skeleton } from "../../components/ui/misc";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import { cn, formatDateTime, formatRelative } from "../../lib/utils";

const ICONS: Record<string, React.ReactNode> = {
  "task.created": <Plus className="h-3.5 w-3.5" />,
  "task.status_changed": <ArrowRightLeft className="h-3.5 w-3.5" />,
  "task.deleted": <Trash2 className="h-3.5 w-3.5" />,
  "comment.created": <MessageSquare className="h-3.5 w-3.5" />,
  "member.added": <UserPlus className="h-3.5 w-3.5" />,
  "project.created": <FolderPlus className="h-3.5 w-3.5" />,
  "service.created": <Radio className="h-3.5 w-3.5" />,
  "link.created": <Link2 className="h-3.5 w-3.5" />,
  "link.updated": <Link2 className="h-3.5 w-3.5" />,
  "link.deleted": <Link2 className="h-3.5 w-3.5" />,
  "note.created": <FileText className="h-3.5 w-3.5" />,
  "note.updated": <FileText className="h-3.5 w-3.5" />,
  "note.deleted": <FileText className="h-3.5 w-3.5" />,
  "milestone.created": <Flag className="h-3.5 w-3.5" />,
  "milestone.updated": <Flag className="h-3.5 w-3.5" />,
  "milestone.completed": <Flag className="h-3.5 w-3.5" />,
  "milestone.reopened": <Flag className="h-3.5 w-3.5" />,
  "milestone.deleted": <Flag className="h-3.5 w-3.5" />,
  "release.created": <Rocket className="h-3.5 w-3.5" />,
  "release.updated": <Rocket className="h-3.5 w-3.5" />,
  "release.deleted": <Rocket className="h-3.5 w-3.5" />,
  "task.dependency_added": <Lock className="h-3.5 w-3.5" />,
  "task.dependency_removed": <Lock className="h-3.5 w-3.5" />,
};

const TONES: Record<string, string> = {
  "task.created": "bg-indigo-50 text-indigo-600",
  "task.status_changed": "bg-sky-50 text-sky-600",
  "task.deleted": "bg-rose-50 text-rose-600",
  "comment.created": "bg-violet-50 text-violet-600",
  "member.added": "bg-emerald-50 text-emerald-600",
  "project.created": "bg-indigo-50 text-indigo-600",
  "service.created": "bg-amber-50 text-amber-600",
  "link.created": "bg-sky-50 text-sky-600",
  "link.updated": "bg-sky-50 text-sky-600",
  "link.deleted": "bg-rose-50 text-rose-600",
  "note.created": "bg-indigo-50 text-indigo-600",
  "note.updated": "bg-indigo-50 text-indigo-600",
  "note.deleted": "bg-rose-50 text-rose-600",
  "milestone.created": "bg-violet-50 text-violet-600",
  "milestone.updated": "bg-violet-50 text-violet-600",
  "milestone.completed": "bg-emerald-50 text-emerald-600",
  "milestone.reopened": "bg-amber-50 text-amber-600",
  "milestone.deleted": "bg-rose-50 text-rose-600",
  "release.created": "bg-emerald-50 text-emerald-600",
  "release.updated": "bg-sky-50 text-sky-600",
  "release.deleted": "bg-rose-50 text-rose-600",
  "task.dependency_added": "bg-amber-50 text-amber-600",
  "task.dependency_removed": "bg-slate-100 text-slate-500",
};

export function ActivityTab({ projectId }: { projectId: number }) {
  const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: queryKeys.activity(projectId),
    queryFn: ({ pageParam }) => api.activity.list(projectId, { limit: 50, cursor: pageParam }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
  const items = data?.pages.flatMap((page) => page.items) ?? [];

  if (isLoading) {
    return (
      <Card className="space-y-3 p-5">
        {[0, 1, 2, 3, 4].map((index) => (
          <Skeleton key={index} className="h-12" />
        ))}
      </Card>
    );
  }

  if (items.length === 0) {
    return (
      <Card>
        <EmptyState
          icon={<ActivityIcon className="h-5 w-5" />}
          title="Aktivite yok"
          description="Görev oluşturma, durum değişikliği ve yorumlar burada listelenir."
        />
      </Card>
    );
  }

  return (
    <Card className="p-5">
      <ol className="relative space-y-5 border-l border-slate-200 pl-6">
        {items.map((item) => (
          <li key={item.id} className="relative">
            <span
              className={cn(
                "absolute -left-[35px] flex h-7 w-7 items-center justify-center rounded-full ring-4 ring-white",
                TONES[item.action] ?? "bg-slate-100 text-slate-500",
              )}
            >
              {ICONS[item.action] ?? <ActivityIcon className="h-3.5 w-3.5" />}
            </span>
            <p className="text-[13px] leading-relaxed text-slate-700">{item.message}</p>
            <p className="mt-0.5 text-[11px] text-slate-400" title={formatDateTime(item.created_at)}>
              {formatRelative(item.created_at)}
            </p>
          </li>
        ))}
      </ol>
      <LoadMore
        className="mt-4"
        hasMore={hasNextPage}
        loading={isFetchingNextPage}
        onLoad={() => void fetchNextPage()}
      />
    </Card>
  );
}
