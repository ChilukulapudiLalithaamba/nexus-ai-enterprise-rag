import { cn } from "@/lib/utils";

type Variant = "info" | "success" | "warning" | "destructive";

const VARIANTS: Record<Variant, string> = {
  info: "border-border bg-muted/40 text-foreground",
  success: "border-success/30 bg-success/5 text-foreground",
  warning: "border-warning/30 bg-warning/10 text-foreground",
  destructive: "border-destructive/30 bg-destructive/5 text-destructive",
};

export function Alert({
  title,
  description,
  variant = "info",
  className,
}: {
  title?: string;
  description?: string;
  variant?: Variant;
  className?: string;
}) {
  return (
    <div className={cn("rounded-lg border p-3 text-sm", VARIANTS[variant], className)} role="alert">
      {title ? <p className="font-medium">{title}</p> : null}
      {description ? <p className="mt-1 text-xs text-muted-foreground">{description}</p> : null}
    </div>
  );
}
