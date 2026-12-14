import type { ReactNode } from "react";

function renderInline(text: string): ReactNode[] {
  const tokens: ReactNode[] = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      tokens.push(
        <strong
          key={`b_${keyIdx++}`}
          className="font-semibold text-[#3A2618] dark:text-[#FFF8EE]"
        >
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      tokens.push(
        <code
          key={`c_${keyIdx++}`}
          className="rounded-md border border-[#EDE0CF] bg-[#FAF2E6] px-1.5 py-0.5 font-mono text-[0.85em] text-[#3A2618] dark:border-[#3D2F24] dark:bg-[#2A2019] dark:text-[#F9D5A7]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("[")) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (linkMatch) {
        const [, label, rawUrl] = linkMatch;
        const safeUrl =
          rawUrl.startsWith("https://") || rawUrl.startsWith("http://")
            ? rawUrl
            : "#";
        tokens.push(
          <a
            key={`a_${keyIdx++}`}
            href={safeUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-[#1F7A6F] underline decoration-[#2A9D8F]/45 underline-offset-2 hover:text-[#2A9D8F] dark:text-[#52C4B6] dark:hover:text-[#7AD7CC]"
          >
            {label}
          </a>
        );
      } else {
        tokens.push(token);
      }
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex));
  }

  return tokens;
}

export function MarkdownProse({ content }: { content: string }) {
  const lines = content.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim().startsWith("```")) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      i++;
      blocks.push(
        <pre
          key={`pre_${blockKey++}`}
          className="my-2.5 overflow-x-auto rounded-xl border border-[#4A3527] bg-[#2C1E15] p-3.5 font-mono text-xs leading-relaxed text-[#FDF6EC] dark:border-[#3D2F24] dark:bg-[#140F0C]"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      continue;
    }

    if (!line.trim()) {
      i++;
      continue;
    }

    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(line.trim());
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = headingMatch[2];
      const cls =
        level === 1
          ? "mt-3 mb-1.5 text-base font-semibold text-[#3A2618] dark:text-[#FFF8EE]"
          : "mt-2.5 mb-1 text-sm font-semibold text-[#3A2618] dark:text-[#FFF8EE]";
      blocks.push(
        <p key={`h_${blockKey++}`} className={cls}>
          {renderInline(headingText)}
        </p>
      );
      i++;
      continue;
    }

    if (/^[-*]\s+/.test(line.trim())) {
      const items: string[] = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul
          key={`ul_${blockKey++}`}
          className="my-2 list-disc space-y-1 pl-5 text-[15px] leading-relaxed text-[#573F2E] dark:text-[#DFCBB8]"
        >
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(line.trim())) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i++;
      }
      blocks.push(
        <ol
          key={`ol_${blockKey++}`}
          className="my-2 list-decimal space-y-1 pl-5 text-[15px] leading-relaxed text-[#573F2E] dark:text-[#DFCBB8]"
        >
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !lines[i].trim().startsWith("```") &&
      !/^(#{1,3})\s+/.test(lines[i].trim()) &&
      !/^[-*]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    blocks.push(
      <p
        key={`p_${blockKey++}`}
        className="my-1.5 text-[15px] leading-relaxed text-[#573F2E] first:mt-0 last:mb-0 dark:text-[#DFCBB8]"
      >
        {renderInline(paraLines.join(" "))}
      </p>
    );
  }

  return <div className="space-y-1">{blocks}</div>;
}
