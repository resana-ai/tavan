/** Keep whitespace intact for exact comparisons, including leading spaces and blank lines. */
export function RunOutput({ label, value, error = false }: { label: string; value: string; error?: boolean }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 text-xs font-semibold">{label}</p>
      <pre
        dir="ltr"
        role="group"
        aria-label={label}
        tabIndex={0}
        className={`max-w-full overflow-x-auto rounded p-2 text-xs focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${error ? "bg-danger-soft" : "bg-surface-2"}`}
      >
        {value}
      </pre>
    </div>
  );
}
