import type { ReactNode } from "react";
import { cleanRawText } from "../utils/formatters";

interface Props {
  text: string | null | undefined;
  emptyText?: string;
}

function renderInline(line: string): ReactNode[] {
  const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={idx}>{part.slice(1, -1)}</code>;
    }
    return <span key={idx}>{part}</span>;
  });
}

/**
 * Safely renders multiline AI / reflection responses into structured headings,
 * paragraphs, and bullet/numbered lists without showing raw markdown or serialization noise.
 */
export function FormattedProse({ text, emptyText }: Props) {
  const cleaned = cleanRawText(text);
  if (!cleaned) {
    return emptyText ? <p style={{ color: "var(--text-muted)", margin: 0 }}>{emptyText}</p> : null;
  }

  const lines = cleaned.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let ulItems: string[] = [];
  let olItems: string[] = [];

  const flushLists = (keyPrefix: number) => {
    if (ulItems.length > 0) {
      blocks.push(
        <ul key={`ul-${keyPrefix}`}>
          {ulItems.map((item, i) => (
            <li key={i}>{renderInline(item)}</li>
          ))}
        </ul>
      );
      ulItems = [];
    }
    if (olItems.length > 0) {
      blocks.push(
        <ol key={`ol-${keyPrefix}`}>
          {olItems.map((item, i) => (
            <li key={i}>{renderInline(item)}</li>
          ))}
        </ol>
      );
      olItems = [];
    }
  };

  lines.forEach((rawLine, index) => {
    const line = rawLine.trim();
    if (!line || line === "---") {
      flushLists(index);
      return;
    }

    // Markdown headings (###, ####, ##)
    const headingMatch = line.match(/^#{1,6}\s+(.+)$/);
    if (headingMatch) {
      flushLists(index);
      blocks.push(<h4 key={`h-${index}`}>{renderInline(headingMatch[1])}</h4>);
      return;
    }

    // Unordered bullet (- or *)
    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (olItems.length > 0) flushLists(index);
      ulItems.push(ulMatch[1]);
      return;
    }

    // Ordered item (1. or 2.)
    const olMatch = line.match(/^\d+[.)]\s+(.+)$/);
    if (olMatch) {
      if (ulItems.length > 0) flushLists(index);
      olItems.push(olMatch[1]);
      return;
    }

    flushLists(index);
    blocks.push(<p key={`p-${index}`}>{renderInline(line)}</p>);
  });

  flushLists(lines.length);

  return <div className="prose">{blocks}</div>;
}
