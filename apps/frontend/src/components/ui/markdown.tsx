import { useMemo } from "react";

import { cn } from "@/lib/utils";

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={index} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.9em]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={index}>{part}</span>;
  });
}

export function Markdown({ content, className }: { content: string; className?: string }) {
  const blocks = useMemo(() => content.split(/```/g), [content]);

  return (
    <div className={cn("space-y-2 text-sm", className)}>
      {blocks.map((block, index) => {
        if (index % 2 === 1) {
          const lines = block.split("\n");
          const language = lines[0]?.trim();
          const code = lines.slice(1).join("\n").trim();
          return (
            <pre key={index} className="overflow-x-auto rounded-md border border-border bg-muted/40 p-3">
              <code className="font-mono text-xs">
                {language ? `// ${language}\n` : ""}
                {code}
              </code>
            </pre>
          );
        }
        return block
          .split(/\n{2,}/)
          .filter(Boolean)
          .map((paragraph, paragraphIndex) => (
            <p key={`${index}-${paragraphIndex}`} className="whitespace-pre-wrap">
              {renderInline(paragraph)}
            </p>
          ));
      })}
    </div>
  );
}
