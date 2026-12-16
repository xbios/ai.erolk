import { clsx, type ClassValue } from "clsx";
import { format, formatDistanceToNowStrict } from "date-fns";
import { tr } from "date-fns/locale";
import { twMerge } from "tailwind-merge";
import type {
  DecisionStatus,
  LinkKind,
  ReleaseEnvironment,
  ReleaseStatus,
  Role,
  ServiceStatus,
  TaskPriority,
  TaskStatus,
} from "./types";

/**
 * Sayfalı yanıtları tek listeye indirir. İmleçli sayfalar arasında bir öğe yer değiştirirse
 * (ör. araya taşınan görev) iki kez görünmesin diye kimliğe göre tekilleştirir.
 */
export function flattenPages<T extends { id: number }>(pages?: { items: T[] }[]): T[] {
  const seen = new Set<number>();
  const result: T[] = [];
  for (const page of pages ?? []) {
    for (const item of page.items) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      result.push(item);
    }
  }
  return result;
}

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** API zaman damgaları UTC'dir ancak "Z" eki olmadan gelebilir. */
export function parseApiDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(value);
  const parsed = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** Yalnızca tarih içeren alanlar (due_date) için. */
export function parseDateOnly(value: string | null | undefined): Date | null {
  if (!value) return null;
  const parsed = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function formatDate(value: string | null | undefined, pattern = "d MMM yyyy"): string {
  const date = parseApiDate(value);
  return date ? format(date, pattern, { locale: tr }) : "—";
}

export function formatDateTime(value: string | null | undefined): string {
  return formatDate(value, "d MMM yyyy · HH:mm");
}

export function formatRelative(value: string | null | undefined): string {
  const date = parseApiDate(value);
  if (!date) return "—";
  return formatDistanceToNowStrict(date, { addSuffix: true, locale: tr });
}

export function formatDueDate(value: string | null): {
  text: string;
  tone: "overdue" | "today" | "soon" | "normal";
} | null {
  const date = parseDateOnly(value);
  if (!date) return null;

  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(date);
  target.setHours(0, 0, 0, 0);
  const days = Math.round((target.getTime() - today.getTime()) / 86_400_000);

  if (days < 0) return { text: `${Math.abs(days)} gün gecikti`, tone: "overdue" };
  if (days === 0) return { text: "Bugün", tone: "today" };
  if (days === 1) return { text: "Yarın", tone: "soon" };
  if (days <= 7) return { text: `${days} gün kaldı`, tone: "soon" };
  return { text: format(date, "d MMM", { locale: tr }), tone: "normal" };
}

export const TASK_STATUSES = ["backlog", "todo", "in_progress", "in_review", "done"] as const;
export const TASK_PRIORITIES = ["low", "medium", "high", "urgent"] as const;

export const STATUS_META: Record<
  TaskStatus,
  { label: string; badge: string; dot: string; accent: string }
> = {
  backlog: {
    label: "Backlog",
    badge: "bg-slate-100 text-slate-600 ring-slate-200",
    dot: "bg-slate-400",
    accent: "bg-slate-300",
  },
  todo: {
    label: "Yapılacak",
    badge: "bg-amber-50 text-amber-700 ring-amber-200",
    dot: "bg-amber-500",
    accent: "bg-amber-400",
  },
  in_progress: {
    label: "Devam ediyor",
    badge: "bg-blue-50 text-blue-700 ring-blue-200",
    dot: "bg-blue-500",
    accent: "bg-blue-400",
  },
  in_review: {
    label: "İncelemede",
    badge: "bg-violet-50 text-violet-700 ring-violet-200",
    dot: "bg-violet-500",
    accent: "bg-violet-400",
  },
  done: {
    label: "Tamamlandı",
    badge: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    dot: "bg-emerald-500",
    accent: "bg-emerald-400",
  },
};

export const PRIORITY_META: Record<
  TaskPriority,
  { label: string; badge: string; dot: string }
> = {
  low: { label: "Düşük", badge: "bg-slate-50 text-slate-600 ring-slate-200", dot: "bg-slate-400" },
  medium: { label: "Orta", badge: "bg-sky-50 text-sky-700 ring-sky-200", dot: "bg-sky-500" },
  high: { label: "Yüksek", badge: "bg-amber-50 text-amber-700 ring-amber-200", dot: "bg-amber-500" },
  urgent: { label: "Acil", badge: "bg-rose-50 text-rose-700 ring-rose-200", dot: "bg-rose-500" },
};

export const SERVICE_META: Record<ServiceStatus, { label: string; badge: string; dot: string }> =
  {
    up: {
      label: "Çalışıyor",
      badge: "bg-emerald-50 text-emerald-700 ring-emerald-200",
      dot: "bg-emerald-500",
    },
    down: { label: "Kapalı", badge: "bg-rose-50 text-rose-700 ring-rose-200", dot: "bg-rose-500" },
    degraded: {
      label: "Yavaş",
      badge: "bg-amber-50 text-amber-700 ring-amber-200",
      dot: "bg-amber-500",
    },
    unknown: {
      label: "Bilinmiyor",
      badge: "bg-slate-100 text-slate-600 ring-slate-200",
      dot: "bg-slate-400",
    },
  };

export const ROLE_META: Record<Role, string> = {
  owner: "Sahip",
  admin: "Yönetici",
  member: "Üye",
  viewer: "İzleyici",
};

export const LINK_KIND_META: Record<LinkKind, string> = {
  repo: "Depo",
  local: "Yerel depo",
  deploy: "Yayın / ortam",
  docs: "Doküman",
  design: "Tasarım",
  ci: "CI / pipeline",
  other: "Diğer",
};

export const RELEASE_ENV_META: Record<
  ReleaseEnvironment,
  { label: string; badge: string }
> = {
  development: { label: "Geliştirme", badge: "bg-slate-100 text-slate-600 ring-slate-200" },
  staging: { label: "Staging", badge: "bg-amber-50 text-amber-700 ring-amber-200" },
  production: { label: "Production", badge: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  other: { label: "Diğer", badge: "bg-slate-100 text-slate-600 ring-slate-200" },
};

export const RELEASE_STATUS_META: Record<ReleaseStatus, { label: string; badge: string }> = {
  planned: { label: "Planlandı", badge: "bg-slate-100 text-slate-600 ring-slate-200" },
  deployed: { label: "Yayında", badge: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  failed: { label: "Başarısız", badge: "bg-rose-50 text-rose-700 ring-rose-200" },
  rolled_back: { label: "Geri alındı", badge: "bg-amber-50 text-amber-700 ring-amber-200" },
};

export const DECISION_STATUS_META: Record<DecisionStatus, { label: string; badge: string }> = {
  proposed: { label: "Önerildi", badge: "bg-sky-50 text-sky-700 ring-sky-200" },
  accepted: { label: "Kabul edildi", badge: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  rejected: { label: "Reddedildi", badge: "bg-rose-50 text-rose-700 ring-rose-200" },
  deprecated: { label: "Kullanımdan kalktı", badge: "bg-amber-50 text-amber-700 ring-amber-200" },
  superseded: { label: "Yerine yenisi geçti", badge: "bg-slate-100 text-slate-500 ring-slate-200" },
};

/** 7 -> "ADR-007" (backend `decision_code` ile aynı biçim). */
export function decisionCode(number: number): string {
  return `ADR-${String(number).padStart(3, "0")}`;
}

/** ("PLT", 12) -> "PLT-12" (Telegram botundaki `task_code` ile aynı biçim). */
export function taskCode(projectKey: string, number: number): string {
  return `${projectKey}-${number}`;
}

const AVATAR_COLORS = [
  "bg-indigo-500",
  "bg-sky-500",
  "bg-emerald-500",
  "bg-amber-500",
  "bg-rose-500",
  "bg-violet-500",
  "bg-teal-500",
  "bg-orange-500",
];

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function avatarColor(name: string): string {
  let hash = 0;
  for (const char of name) hash = (hash + char.charCodeAt(0)) % 997;
  return AVATAR_COLORS[hash % AVATAR_COLORS.length];
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Beklenmeyen bir hata oluştu";
}

export function clampPercent(value: number): number {
  return Math.max(0, Math.min(100, Math.round(value)));
}
