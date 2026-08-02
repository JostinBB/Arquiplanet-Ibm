import katex from "katex";
import "katex/dist/katex.min.css";

export function Formula({
  expression,
  label,
}: {
  expression: string;
  label: string;
}) {
  return (
    <span
      className="formula"
      aria-label={label}
      dangerouslySetInnerHTML={{
        __html: katex.renderToString(expression, { throwOnError: false }),
      }}
    />
  );
}
