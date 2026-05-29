import { useEffect, useRef, useState } from "react";

export const PRESET_SWATCHES = [
  "#0f172a", "#475569", "#94a3b8", "#ffffff",
  "#ef4444", "#f97316", "#eab308", "#22c55e",
  "#06b6d4", "#3b82f6", "#8b5cf6", "#ec4899",
  "#fde68a", "#bbf7d0", "#bae6fd", "#fbcfe8",
];

interface Props {
  value: string;
  onChange: (color: string) => void;
  title: string;
  icon: React.ReactNode;
  /** Допускает значение "transparent" — для контура rect/ellipse без обводки. */
  allowTransparent?: boolean;
}

export function ColorPicker({
  value,
  onChange,
  title,
  icon,
  allowTransparent = false,
}: Props): JSX.Element {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  // закрываем по клику снаружи и Escape
  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        title={title}
        aria-label={title}
        onClick={() => setOpen((o) => !o)}
        className="btn-ghost relative px-2 py-1.5"
      >
        <span className="relative inline-block h-4 w-4">
          {icon}
          <span
            className="absolute -bottom-0.5 left-0 h-1.5 w-full rounded-sm border border-line"
            style={{ background: value === "transparent" ? "none" : value }}
          />
        </span>
      </button>

      {open && (
        <div className="absolute right-0 top-full z-20 mt-1 w-44 rounded-md border border-line bg-panel p-2 shadow-lg">
          <div className="grid grid-cols-4 gap-1.5">
            {allowTransparent && (
              <button
                type="button"
                aria-label="Без заливки"
                title="Без заливки"
                onClick={() => {
                  onChange("transparent");
                  setOpen(false);
                }}
                className={`h-6 w-6 rounded border border-line ${
                  value === "transparent" ? "ring-2 ring-accent" : ""
                }`}
                style={{
                  backgroundImage:
                    "linear-gradient(45deg, #ef4444 25%, transparent 25%, transparent 75%, #ef4444 75%), linear-gradient(45deg, #ef4444 25%, transparent 25%, transparent 75%, #ef4444 75%)",
                  backgroundSize: "8px 8px",
                  backgroundPosition: "0 0, 4px 4px",
                }}
              />
            )}
            {PRESET_SWATCHES.map((c) => (
              <button
                key={c}
                type="button"
                aria-label={c}
                title={c}
                onClick={() => {
                  onChange(c);
                  setOpen(false);
                }}
                className={`h-6 w-6 rounded border border-line ${
                  value.toLowerCase() === c.toLowerCase() ? "ring-2 ring-accent" : ""
                }`}
                style={{ background: c }}
              />
            ))}
          </div>
          <label className="mt-2 flex items-center gap-2 text-xs text-muted">
            <input
              type="color"
              value={value === "transparent" ? "#ffffff" : value}
              onChange={(e) => onChange(e.target.value)}
              className="h-6 w-8 cursor-pointer rounded border border-line bg-transparent p-0"
              aria-label="Свой цвет"
            />
            Свой
          </label>
        </div>
      )}
    </div>
  );
}
