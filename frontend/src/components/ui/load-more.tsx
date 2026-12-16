import { ChevronDown } from "lucide-react";
import { Button } from "./button";
import { cn } from "../../lib/utils";

/**
 * Sayfalı listelerin sonundaki "Daha fazla yükle" butonu. `hasMore` yoksa hiçbir şey çizmez.
 * `remaining` verilirse kaç öğenin daha olduğunu gösterir.
 */
export function LoadMore({
  hasMore,
  loading,
  onLoad,
  remaining,
  className,
}: {
  hasMore: boolean;
  loading: boolean;
  onLoad: () => void;
  remaining?: number | null;
  className?: string;
}) {
  if (!hasMore) return null;
  return (
    <Button
      size="sm"
      variant="ghost"
      loading={loading}
      icon={<ChevronDown className="h-3.5 w-3.5" />}
      onClick={onLoad}
      className={cn("w-full justify-center text-slate-500", className)}
    >
      Daha fazla yükle
      {typeof remaining === "number" && remaining > 0 ? (
        <span className="text-slate-400">({remaining.toLocaleString("tr-TR")} kaldı)</span>
      ) : null}
    </Button>
  );
}
