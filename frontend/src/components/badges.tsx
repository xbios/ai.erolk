import { Siren } from "lucide-react";
import type {
  Label,
  Role,
  ServiceBrief,
  ServiceStatus,
  TaskPriority,
  TaskStatus,
} from "../lib/types";
import { PRIORITY_META, ROLE_META, SERVICE_META, STATUS_META } from "../lib/utils";
import { Badge } from "./ui/misc";

export function StatusBadge({ status }: { status: TaskStatus }) {
  const meta = STATUS_META[status];
  return (
    <Badge className={meta.badge} dot={meta.dot}>
      {meta.label}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: TaskPriority }) {
  const meta = PRIORITY_META[priority];
  return (
    <Badge className={meta.badge} dot={meta.dot}>
      {meta.label}
    </Badge>
  );
}

export function ServiceStatusBadge({ status }: { status: ServiceStatus }) {
  const meta = SERVICE_META[status];
  return (
    <Badge className={meta.badge} dot={meta.dot}>
      {meta.label}
    </Badge>
  );
}

/** Servis düşünce izlemenin açtığı olay görevi. */
export function IncidentBadge({ service }: { service: ServiceBrief }) {
  return (
    <span
      className="inline-flex max-w-full items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 ring-1 ring-inset ring-rose-200"
      title={`Olay görevi: "${service.name}" servisi yanıt vermedi`}
    >
      <Siren className="h-3 w-3 shrink-0" />
      <span className="truncate">Olay · {service.name}</span>
    </span>
  );
}

export function RoleBadge({ role }: { role: Role }) {
  const tone =
    role === "owner"
      ? "bg-indigo-50 text-indigo-700 ring-indigo-200"
      : role === "admin"
        ? "bg-violet-50 text-violet-700 ring-violet-200"
        : role === "member"
          ? "bg-sky-50 text-sky-700 ring-sky-200"
          : "bg-slate-100 text-slate-600 ring-slate-200";
  return <Badge className={tone}>{ROLE_META[role]}</Badge>;
}

export function LabelChip({ label }: { label: Label }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium"
      style={{
        color: label.color,
        backgroundColor: `${label.color}12`,
        borderColor: `${label.color}33`,
      }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: label.color }} />
      {label.name}
    </span>
  );
}
