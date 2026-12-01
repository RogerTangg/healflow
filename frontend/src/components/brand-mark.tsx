/** HealFlow mark: a path that breaks and is rejoined one level up — a step that got re-routed. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 20 20" className={className} aria-hidden="true" fill="none">
      <path d="M2 14.5h5.5" stroke="var(--hf-muted)" strokeWidth="2" strokeLinecap="round" />
      <path d="M7.5 14.5 12 5.5h6" stroke="var(--hf-accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="7.5" cy="14.5" r="1.6" fill="var(--hf-accent)" />
    </svg>
  );
}
