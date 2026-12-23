import type { ReactNode } from "react";

/** A very small Markdown subset (paragraphs and **bold**) for the content rules; it renders text nodes only, never HTML. */
export function Prose({ text }: { text: string }) {
  return (
    <div className="max-w-3xl space-y-4 leading-relaxed">
      {text.split(/\n{2,}/).map((paragraph) => (
        <p key={paragraph}>
          {paragraph
            .split(/(\*\*[^*]+\*\*)/g)
            .map((part, i): ReactNode => (part.startsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part))}
        </p>
      ))}
    </div>
  );
}
