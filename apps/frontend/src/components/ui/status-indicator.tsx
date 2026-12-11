import { cn } from "@/lib/utils";

export function StatusIndicator({
  status,
  label,
  className,
}: {
  status: "up" | "down" | "pending" | "unknown";
  label?: string;
  className?: string;
}) {
  const color =
    status === "up"
      ? "bg-success"
      : status === "down"
        ? "bg-destructive"
        : status === "pending"
          ? "bg-warning"
          : "bg-muted-foreground";

  return (
    <span className={cn("inline-flex items-center gap-2 text-xs", className)}>
      <span className={cn("h-2 w-2 rounded-full", color)} aria-hidden="true" />
      <span>{label ?? status}</span>
    </span>
  );
}
