/** Preserve code indentation. On phones the reader can pan each excerpt with arrow keys. */
export function CodeExcerpt({ label, code }: { label: string; code: string }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 text-xs font-semibold">{label}</p>
      <pre
        dir="ltr"
        role="group"
        aria-label={label}
        tabIndex={0}
        className="max-w-full overflow-x-auto rounded-md bg-surface-2 p-2 text-xs focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        {code}
      </pre>
    </div>
  );
}
