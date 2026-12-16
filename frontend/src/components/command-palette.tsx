import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  Activity,
  FolderKanban,
  LayoutDashboard,
  ListTodo,
  Plus,
  Search,
  Settings,
  Users,
} from "lucide-react";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import { STATUS_META, cn, taskCode } from "../lib/utils";

type PaletteItem = {
  id: string;
  label: string;
  hint?: string;
  group: string;
  icon: React.ElementType;
  to: string;
};

const NAVIGATION: PaletteItem[] = [
  {
    id: "nav-dashboard",
    label: "Panel",
    group: "Sayfalar",
    icon: LayoutDashboard,
    to: "/dashboard",
  },
  {
    id: "nav-projects",
    label: "Projeler",
    group: "Sayfalar",
    icon: FolderKanban,
    to: "/projects",
  },
  { id: "nav-monitoring", label: "İzleme", group: "Sayfalar", icon: Activity, to: "/monitoring" },
  { id: "nav-settings", label: "Ayarlar", group: "Sayfalar", icon: Settings, to: "/settings" },
];

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [active, setActive] = useState(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 200);
    return () => window.clearTimeout(timer);
  }, [query]);

  const projectId = useMemo(() => {
    const match = /^\/projects\/(\d+)/.exec(location.pathname);
    return match ? Number(match[1]) : null;
  }, [location.pathname]);

  const { data: projects = [] } = useQuery({
    queryKey: queryKeys.projects,
    queryFn: () => api.projects.list(),
    enabled: open,
  });

  // Görev araması sunucuda: başlık, açıklama ve numara (12, DEVT-12) eşleşir; projenin
  // tüm görevleri yüklenmez.
  const { data: tasks = [] } = useQuery({
    queryKey: queryKeys.tasks(projectId ?? 0, { view: "palette", q: debouncedQuery }),
    queryFn: () =>
      api.tasks.list(projectId as number, { q: debouncedQuery || undefined, limit: 8 }),
    select: (page) => page.items,
    placeholderData: keepPreviousData,
    enabled: open && projectId !== null,
  });

  const projectKey = projects.find((project) => project.id === projectId)?.key;

  const items = useMemo(() => {
    const list: PaletteItem[] = [...NAVIGATION];

    for (const project of projects) {
      list.push({
        id: `project-${project.id}`,
        label: project.name,
        hint: project.key,
        group: "Projeler",
        icon: FolderKanban,
        to: `/projects/${project.id}`,
      });
    }

    if (projectId !== null) {
      list.push({
        id: "action-new-task",
        label: "Yeni görev oluştur",
        hint: "Bu projede",
        group: "Eylemler",
        icon: Plus,
        to: `/projects/${projectId}?new=1`,
      });
    }

    return list;
  }, [projects, projectId]);

  const taskItems = useMemo<PaletteItem[]>(
    () =>
      tasks.map((task) => ({
        id: `task-${task.id}`,
        label: task.title,
        hint: projectKey
          ? `${taskCode(projectKey, task.number)} · ${STATUS_META[task.status].label}`
          : STATUS_META[task.status].label,
        group: "Görevler",
        icon: ListTodo,
        to: `/projects/${task.project_id}?task=${task.id}`,
      })),
    [tasks, projectKey],
  );

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("tr");
    const local = needle
      ? items.filter((item) =>
          `${item.label} ${item.hint ?? ""} ${item.group}`
            .toLocaleLowerCase("tr")
            .includes(needle),
        )
      : items;
    // Görevler sunucuda filtrelendi (açıklama/numara eşleşmeleri de dahil); yerelde elenmez.
    const actions = local.filter((item) => item.group === "Eylemler");
    const others = local.filter((item) => item.group !== "Eylemler");
    return [...others.slice(0, 14 - taskItems.length - actions.length), ...taskItems, ...actions];
  }, [items, taskItems, query]);

  const groups = useMemo(() => {
    const map = new Map<string, { item: PaletteItem; index: number }[]>();
    filtered.forEach((item, index) => {
      const bucket = map.get(item.group) ?? [];
      bucket.push({ item, index });
      map.set(item.group, bucket);
    });
    return Array.from(map.entries());
  }, [filtered]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActive(0);
    }
  }, [open]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  useEffect(() => {
    document
      .querySelector(`[data-palette-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active]);

  if (!open) return null;

  function select(item: PaletteItem) {
    onClose();
    navigate(item.to);
  }

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[12vh]">
      <div
        className="animate-fade fixed inset-0 bg-slate-900/40 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label="Komut paleti"
        className="animate-rise relative z-10 w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl shadow-slate-900/20"
      >
        <div className="flex items-center gap-2.5 border-b border-slate-100 px-4">
          <Search className="h-4 w-4 shrink-0 text-slate-400" />
          <input
            autoFocus
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setActive((current) => Math.min(current + 1, Math.max(filtered.length - 1, 0)));
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActive((current) => Math.max(current - 1, 0));
              } else if (event.key === "Enter") {
                event.preventDefault();
                const item = filtered[active];
                if (item) select(item);
              } else if (event.key === "Escape") {
                event.preventDefault();
                onClose();
              }
            }}
            placeholder="Proje, görev veya sayfa ara..."
            className="h-12 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400"
          />
          <kbd className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
            esc
          </kbd>
        </div>

        <div className="max-h-[52vh] overflow-y-auto py-1.5">
          {filtered.length === 0 ? (
            <p className="px-4 py-10 text-center text-xs text-slate-400">
              Sonuç bulunamadı. Proje adı veya görev başlığıyla aramayı dene.
            </p>
          ) : (
            groups.map(([group, entries]) => (
              <div key={group} className="mb-1">
                <p className="px-4 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                  {group}
                </p>
                {entries.map(({ item, index }) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      data-palette-index={index}
                      onMouseEnter={() => setActive(index)}
                      onClick={() => select(item)}
                      className={cn(
                        "flex w-full items-center gap-2.5 px-4 py-2 text-left transition-colors",
                        index === active ? "bg-indigo-50 text-indigo-700" : "text-slate-700",
                      )}
                    >
                      <Icon
                        className={cn(
                          "h-4 w-4 shrink-0",
                          index === active ? "text-indigo-600" : "text-slate-400",
                        )}
                      />
                      <span className="min-w-0 flex-1 truncate text-[13px] font-medium">
                        {item.label}
                      </span>
                      {item.hint ? (
                        <span className="shrink-0 text-[11px] text-slate-400">{item.hint}</span>
                      ) : null}
                      <span className="sr-only">Aç</span>
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        <footer className="flex items-center gap-4 border-t border-slate-100 bg-slate-50/70 px-4 py-2 text-[10px] text-slate-400">
          <span>↑↓ gez</span>
          <span>↵ aç</span>
          <span>esc kapat</span>
          <span className="ml-auto flex items-center gap-1">
            <Users className="h-3 w-3" />
            {filtered.length} sonuç
          </span>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
