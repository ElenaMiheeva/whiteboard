import {
  ArrowRight,
  Circle,
  Eraser,
  MousePointer2,
  PaintBucket,
  Palette,
  PenLine,
  Pencil,
  Redo2,
  Square,
  StickyNote,
  Trash2,
  Type,
  Undo2,
} from "lucide-react";
import { ColorPicker } from "./ColorPicker";

export type Tool =
  | "select"
  | "pen"
  | "rect"
  | "ellipse"
  | "line"
  | "arrow"
  | "text"
  | "sticker";

interface Props {
  tool: Tool;
  onChange: (t: Tool) => void;
  onUndo: () => void;
  onRedo: () => void;
  onDeleteSelected: () => void;
  onClearAll: () => void;
  hasSelection: boolean;
  canEdit: boolean;
  // colors
  fillColor: string;
  strokeColor: string;
  textColor: string;
  onFillColorChange: (c: string) => void;
  onStrokeColorChange: (c: string) => void;
  onTextColorChange: (c: string) => void;
}

const TOOLS: { id: Tool; label: string; icon: React.ReactNode }[] = [
  { id: "select", label: "Выбор", icon: <MousePointer2 className="h-4 w-4" /> },
  { id: "pen", label: "Перо", icon: <Pencil className="h-4 w-4" /> },
  { id: "rect", label: "Прямоугольник", icon: <Square className="h-4 w-4" /> },
  { id: "ellipse", label: "Эллипс", icon: <Circle className="h-4 w-4" /> },
  { id: "line", label: "Линия", icon: <PenLine className="h-4 w-4" /> },
  { id: "arrow", label: "Стрелка", icon: <ArrowRight className="h-4 w-4" /> },
  { id: "text", label: "Текст", icon: <Type className="h-4 w-4" /> },
  { id: "sticker", label: "Стикер", icon: <StickyNote className="h-4 w-4" /> },
];

export function Toolbar({
  tool,
  onChange,
  onUndo,
  onRedo,
  onDeleteSelected,
  onClearAll,
  hasSelection,
  canEdit,
  fillColor,
  strokeColor,
  textColor,
  onFillColorChange,
  onStrokeColorChange,
  onTextColorChange,
}: Props): JSX.Element {
  return (
    <div className="absolute left-1/2 top-3 z-10 flex -translate-x-1/2 items-center gap-1 rounded-lg border border-line bg-panel/95 p-1 shadow-lg backdrop-blur">
      {TOOLS.map((t) => (
        <button
          key={t.id}
          aria-label={t.label}
          title={t.label}
          disabled={!canEdit && t.id !== "select"}
          className={`btn-ghost px-2 py-1.5 ${
            tool === t.id ? "bg-accent text-white hover:bg-accent" : ""
          }`}
          onClick={() => onChange(t.id)}
        >
          {t.icon}
        </button>
      ))}

      <span className="mx-1 h-5 w-px bg-line" />

      {/* Цвета */}
      <ColorPicker
        value={fillColor}
        onChange={onFillColorChange}
        title="Цвет заливки"
        icon={<PaintBucket className="h-4 w-4" />}
        allowTransparent
      />
      <ColorPicker
        value={strokeColor}
        onChange={onStrokeColorChange}
        title="Цвет линии / контура"
        icon={<Palette className="h-4 w-4" />}
      />
      <ColorPicker
        value={textColor}
        onChange={onTextColorChange}
        title="Цвет шрифта"
        icon={<Type className="h-4 w-4" />}
      />

      <span className="mx-1 h-5 w-px bg-line" />

      <button
        title="Отменить (Cmd/Ctrl+Z)"
        aria-label="Undo"
        className="btn-ghost px-2 py-1.5"
        onClick={onUndo}
        disabled={!canEdit}
      >
        <Undo2 className="h-4 w-4" />
      </button>
      <button
        title="Повторить (Cmd/Ctrl+Shift+Z)"
        aria-label="Redo"
        className="btn-ghost px-2 py-1.5"
        onClick={onRedo}
        disabled={!canEdit}
      >
        <Redo2 className="h-4 w-4" />
      </button>

      <span className="mx-1 h-5 w-px bg-line" />

      <button
        title="Удалить выделенное (Del / Backspace)"
        aria-label="Удалить выделенное"
        className="btn-ghost px-2 py-1.5 text-red-500 disabled:opacity-40"
        onClick={onDeleteSelected}
        disabled={!canEdit || !hasSelection}
      >
        <Trash2 className="h-4 w-4" />
      </button>
      <button
        title="Очистить весь лист"
        aria-label="Очистить весь лист"
        className="btn-ghost px-2 py-1.5 text-red-500 disabled:opacity-40"
        onClick={onClearAll}
        disabled={!canEdit}
      >
        <Eraser className="h-4 w-4" />
      </button>
    </div>
  );
}
