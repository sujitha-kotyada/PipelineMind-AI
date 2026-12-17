import { useState } from "react";
import { cleanRawText } from "../utils/formatters";

interface Props {
  logs: string | null | undefined;
  initialLines?: number;
}

export function LogViewer({ logs, initialLines = 12 }: Props) {
  const [expanded, setExpanded] = useState(false);
  const cleaned = cleanRawText(logs);

  if (!cleaned) {
    return <p style={{ color: "var(--text-muted)", margin: 0 }}>No execution logs recorded.</p>;
  }

  const lines = cleaned.split(/\r?\n/).filter((l) => l.trim().length > 0);
  const visible = expanded ? lines : lines.slice(0, initialLines);
  const hasMore = lines.length > initialLines;

  return (
    <div>
      <div className="log-box">
        {visible.map((line, i) => {
          const upper = line.toUpperCase();
          const cls = upper.includes("ERROR")
            ? "log-line-error"
            : upper.includes("WARN")
              ? "log-line-warn"
              : "log-line-info";
          return (
            <div key={i} className={cls} style={{ overflowWrap: "anywhere" }}>
              {line}
            </div>
          );
        })}
      </div>
      {hasMore && (
        <button
          type="button"
          className="btn btn-sm"
          style={{ marginTop: 8 }}
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? "Show fewer log lines" : `Show all ${lines.length} log lines`}
        </button>
      )}
    </div>
  );
}
