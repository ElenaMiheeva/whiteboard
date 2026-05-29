import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Layer, Stage } from "react-konva";
import * as Y from "yjs";
import type { KonvaEventObject } from "konva/lib/Node";

const uuid = () => crypto.randomUUID();
import { useBoard } from "@/api/queries";
import { useAuthStore } from "@/store/auth";
import { ErrorState, LoadingState } from "@/components/ErrorState";
import { useBoardSync } from "@/board/useBoardSync";
import { useShapes } from "@/board/useShapes";
import { Toolbar, type Tool } from "@/board/Toolbar";
import { ShapeRenderer } from "@/board/ShapeRenderer";
import { PresenceCursors } from "@/board/PresenceCursors";
import { StatusBadge } from "@/board/StatusBadge";
import { type Shape } from "@whiteboard/shared";

const DEFAULT_FILL = "#fbbf24";
const DEFAULT_STROKE = "#1e293b";
const DEFAULT_TEXT = "#0f172a";
const STICKER_FILL = "#fde68a";

export default function BoardPage(): JSX.Element {
  const { id = "" } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const accessToken = useAuthStore((s) => s.access_token);
  const board = useBoard(id);

  const sync = useBoardSync({ boardId: id, accessToken: accessToken ?? "" });
  const { shapes, upsert, update, remove, shapesMap } = useShapes(sync.doc);

  const [tool, setTool] = useState<Tool>("select");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [fillColor, setFillColor] = useState<string>(DEFAULT_FILL);
  const [strokeColor, setStrokeColor] = useState<string>(DEFAULT_STROKE);
  const [textColor, setTextColor] = useState<string>(DEFAULT_TEXT);
  const drawingRef = useRef<{ id: string; tool: Tool; startX: number; startY: number } | null>(
    null,
  );
  const undoMgr = useMemo(
    () => new Y.UndoManager([shapesMap], { trackedOrigins: new Set(["local"]) }),
    [shapesMap],
  );

  const canEdit = sync.myRole === "OWNER" || sync.myRole === "EDITOR";

  // hotkeys
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const meta = e.metaKey || e.ctrlKey;
      if (meta && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault();
        undoMgr.undo();
      } else if ((meta && e.shiftKey && e.key.toLowerCase() === "z") || (meta && e.key === "y")) {
        e.preventDefault();
        undoMgr.redo();
      } else if ((e.key === "Delete" || e.key === "Backspace") && selectedId && canEdit) {
        e.preventDefault();
        remove(selectedId);
        setSelectedId(null);
      } else if (e.key === "Escape") {
        setSelectedId(null);
        setTool("select");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undoMgr, selectedId, remove, canEdit]);

  if (board.isLoading) return <LoadingState />;
  if (board.isError || !board.data) return <ErrorState message="Доска не найдена" />;

  // если есть выделение — цветовой пикер применяет цвет к нему;
  // иначе — это default для следующих фигур.
  const applyColor = (channel: "fill" | "stroke" | "text", color: string): void => {
    if (channel === "fill") setFillColor(color);
    if (channel === "stroke") setStrokeColor(color);
    if (channel === "text") setTextColor(color);
    if (!selectedId) return;
    const m = shapesMap.get(selectedId);
    if (!m) return;
    const type = m.get("type") as Shape["type"] | undefined;
    if (!type) return;
    if (channel === "fill") {
      if (type === "rect" || type === "ellipse" || type === "sticker") {
        update(selectedId, { fill: color } as Partial<Shape>);
      } else if (type === "text") {
        // у plain-текста "фон" не выводится, но сохраним поле для консистентности
        update(selectedId, { fill: color } as Partial<Shape>);
      }
    } else if (channel === "stroke") {
      if (type === "line" || type === "arrow" || type === "pen") {
        // у этих типов историческая семантика: цвет хранится в shape.fill
        update(selectedId, { fill: color } as Partial<Shape>);
      } else {
        update(selectedId, { stroke: color, strokeWidth: 2 } as Partial<Shape>);
      }
    } else if (channel === "text") {
      if (type === "text" || type === "sticker") {
        update(selectedId, { textColor: color } as unknown as Partial<Shape>);
      }
    }
  };

  const handleClearAll = (): void => {
    if (!canEdit) return;
    const n = shapesMap.size;
    if (n === 0) return;
    if (!confirm(`Удалить все фигуры на доске (${n})? Действие можно отменить через Cmd/Ctrl+Z.`)) {
      return;
    }
    sync.doc.transact(() => {
      Array.from(shapesMap.keys()).forEach((k) => shapesMap.delete(k));
    }, "local");
    setSelectedId(null);
  };

  const handleStageMouseDown = (e: KonvaEventObject<MouseEvent>) => {
    if (!canEdit) return;
    const pos = e.target.getStage()?.getRelativePointerPosition();
    if (!pos) return;

    if (tool === "select") {
      if (e.target === e.target.getStage()) setSelectedId(null);
      return;
    }

    const shapeId = uuid();
    drawingRef.current = { id: shapeId, tool, startX: pos.x, startY: pos.y };

    if (tool === "pen") {
      upsert({
        id: shapeId,
        type: "pen",
        x: 0,
        y: 0,
        rotation: 0,
        fill: strokeColor,
        strokeWidth: 2,
        z: shapes.length,
        points: [pos.x, pos.y],
      } as Shape);
    } else if (tool === "rect" || tool === "ellipse") {
      upsert({
        id: shapeId,
        type: tool,
        x: pos.x,
        y: pos.y,
        w: 1,
        h: 1,
        rotation: 0,
        fill: fillColor,
        stroke: strokeColor,
        strokeWidth: 2,
        z: shapes.length,
      } as Shape);
    } else if (tool === "line" || tool === "arrow") {
      upsert({
        id: shapeId,
        type: tool,
        x: pos.x,
        y: pos.y,
        rotation: 0,
        fill: strokeColor,
        strokeWidth: 2,
        z: shapes.length,
        points: [0, 0, 0, 0],
      } as Shape);
    } else if (tool === "text" || tool === "sticker") {
      const text = window.prompt("Текст:") ?? "";
      if (!text) {
        drawingRef.current = null;
        return;
      }
      upsert({
        id: shapeId,
        type: tool,
        x: pos.x,
        y: pos.y,
        w: tool === "sticker" ? 160 : 200,
        h: tool === "sticker" ? 100 : 24,
        rotation: 0,
        fill: tool === "sticker" ? (fillColor === "transparent" ? STICKER_FILL : fillColor) : fillColor,
        textColor,
        z: shapes.length,
        text,
        fontSize: tool === "sticker" ? 14 : 16,
      } as unknown as Shape);
      drawingRef.current = null;
      setTool("select");
      setSelectedId(shapeId);
    }
  };

  const handleStageMouseMove = (e: KonvaEventObject<MouseEvent>) => {
    const pos = e.target.getStage()?.getRelativePointerPosition();
    if (pos) sync.sendCursor(pos.x, pos.y);

    const drawing = drawingRef.current;
    if (!drawing || !pos) return;
    const m = shapesMap.get(drawing.id);
    if (!m) return;
    const t = drawing.tool;
    if (t === "rect" || t === "ellipse") {
      update(drawing.id, {
        w: Math.abs(pos.x - drawing.startX),
        h: Math.abs(pos.y - drawing.startY),
        x: Math.min(pos.x, drawing.startX),
        y: Math.min(pos.y, drawing.startY),
      } as Partial<Shape>);
    } else if (t === "line" || t === "arrow") {
      update(drawing.id, {
        points: [0, 0, pos.x - drawing.startX, pos.y - drawing.startY],
      } as Partial<Shape>);
    } else if (t === "pen") {
      const arr = (m.get("points") as number[] | undefined) ?? [];
      arr.push(pos.x, pos.y);
      update(drawing.id, { points: arr } as Partial<Shape>);
    }
  };

  const handleStageMouseUp = () => {
    drawingRef.current = null;
  };

  return (
    <div className="relative h-[calc(100vh-56px)] w-full overflow-hidden">
      <Toolbar
        tool={tool}
        onChange={setTool}
        onUndo={() => undoMgr.undo()}
        onRedo={() => undoMgr.redo()}
        onDeleteSelected={() => {
          if (selectedId && canEdit) {
            remove(selectedId);
            setSelectedId(null);
          }
        }}
        onClearAll={handleClearAll}
        hasSelection={Boolean(selectedId)}
        canEdit={canEdit}
        fillColor={fillColor}
        strokeColor={strokeColor}
        textColor={textColor}
        onFillColorChange={(c) => applyColor("fill", c)}
        onStrokeColorChange={(c) => applyColor("stroke", c)}
        onTextColorChange={(c) => applyColor("text", c)}
      />
      <div className="absolute right-3 top-3 z-10 flex items-center gap-2">
        <StatusBadge status={sync.status} />
        <span className="rounded-full bg-panel px-2 py-0.5 text-xs text-subtle">
          {board.data.title}
        </span>
        <button
          onClick={() => navigate(`/boards/${id}/settings`)}
          className="btn-ghost text-xs"
        >
          Настройки
        </button>
      </div>
      <PeersStrip peers={sync.peers} myUserId={sync.myUserId} />

      <Stage
        width={window.innerWidth}
        height={window.innerHeight - 56}
        onMouseDown={handleStageMouseDown}
        onMouseMove={handleStageMouseMove}
        onMouseUp={handleStageMouseUp}
        onTouchStart={handleStageMouseDown}
        onTouchMove={handleStageMouseMove}
        onTouchEnd={handleStageMouseUp}
        className="bg-canvas"
      >
        <Layer>
          {shapes.map((shape) => (
            <ShapeRenderer
              key={shape.id}
              shape={shape}
              isSelected={selectedId === shape.id}
              draggable={canEdit && tool === "select"}
              onSelect={(id) => setSelectedId(id)}
              onChange={(patch) => update(shape.id, patch)}
            />
          ))}
        </Layer>
        <Layer listening={false}>
          <PresenceCursors cursors={sync.cursors} />
        </Layer>
      </Stage>
    </div>
  );
}

function PeersStrip({
  peers,
  myUserId,
}: {
  peers: Map<string, { name: string; color: string }>;
  myUserId: string | null;
}): JSX.Element {
  const others = Array.from(peers.entries()).filter(([id]) => id !== myUserId);
  if (others.length === 0) return <></>;
  return (
    <div className="absolute left-3 top-3 z-10 flex items-center gap-1">
      {others.map(([id, p]) => (
        <span
          key={id}
          title={p.name}
          className="flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold uppercase text-white shadow"
          style={{ background: `#${p.color}` }}
        >
          {p.name.slice(0, 1)}
        </span>
      ))}
    </div>
  );
}
