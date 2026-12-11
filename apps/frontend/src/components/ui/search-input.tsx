import { Input } from "./input";
import { cn } from "@/lib/utils";

export function SearchInput({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="relative">
      <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground">
        ⌕
      </span>
      <Input className={cn("pl-8", className)} {...props} />
    </div>
  );
}
