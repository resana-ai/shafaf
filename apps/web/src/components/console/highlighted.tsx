/** A moderator's text with the personal data the rules found marked (colour never alone: the kind is spelled out). The author is never shown. */
export function Highlighted({
  text,
  spans,
}: {
  text: string;
  spans: { start: number; end: number; kind: string; severity: string }[];
}) {
  const sorted = [...spans].sort((a, b) => a.start - b.start);
  const parts: React.ReactNode[] = [];
  let at = 0;
  sorted.forEach((span, i) => {
    if (span.start < at) return;
    parts.push(text.slice(at, span.start));
    parts.push(
      <mark
        key={i}
        className={`rounded px-0.5 ${span.severity === "block" ? "bg-danger-soft text-danger-fg" : "bg-warning-soft text-warning-fg"}`}
        title={span.kind}
      >
        {text.slice(span.start, span.end)}
        <sup className="ms-0.5 text-[0.65rem]">[{span.kind}]</sup>
      </mark>,
    );
    at = span.end;
  });
  parts.push(text.slice(at));
  return (
    <p className="whitespace-pre-line text-sm leading-relaxed" dir="auto">
      {parts}
    </p>
  );
}
