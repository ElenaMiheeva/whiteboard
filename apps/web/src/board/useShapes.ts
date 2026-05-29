/**
 * React-обёртка над Y.Map<string, Y.Map<string, any>> для фигур.
 * Возвращает плоский снимок фигур + операции upsert/update/delete.
 */
import { useEffect, useRef, useState } from "react";
import * as Y from "yjs";
import type { Shape } from "@whiteboard/shared";

const SHAPES_KEY = "shapes";

function ymapToShape(id: string, m: Y.Map<unknown>): Shape | null {
  const obj: Record<string, unknown> = { id };
  m.forEach((v, k) => {
    obj[k] = v;
  });
  if (typeof obj.type !== "string") return null;
  return obj as unknown as Shape;
}

export function useShapes(doc: Y.Doc): {
  shapes: Shape[];
  upsert: (shape: Shape) => void;
  update: (id: string, patch: Partial<Shape>) => void;
  remove: (id: string) => void;
  shapesMap: Y.Map<Y.Map<unknown>>;
} {
  const shapesMap = doc.getMap<Y.Map<unknown>>(SHAPES_KEY);
  const [snapshot, setSnapshot] = useState<Shape[]>(() => collect(shapesMap));
  const debounceRef = useRef<number | null>(null);

  useEffect(() => {
    const onChange = () => {
      // батчим обновления react-state, чтобы не бить FPS
      if (debounceRef.current != null) cancelAnimationFrame(debounceRef.current);
      debounceRef.current = requestAnimationFrame(() => {
        setSnapshot(collect(shapesMap));
      });
    };
    shapesMap.observeDeep(onChange);
    setSnapshot(collect(shapesMap));
    return () => shapesMap.unobserveDeep(onChange);
  }, [shapesMap]);

  const upsert = (shape: Shape) => {
    doc.transact(() => {
      const existing = shapesMap.get(shape.id);
      const m = existing ?? new Y.Map();
      for (const [k, v] of Object.entries(shape)) {
        m.set(k, v);
      }
      m.set("updated_at", Date.now());
      if (!existing) shapesMap.set(shape.id, m);
    }, "local");
  };

  const update = (id: string, patch: Partial<Shape>) => {
    const m = shapesMap.get(id);
    if (!m) return;
    doc.transact(() => {
      for (const [k, v] of Object.entries(patch)) {
        if (v !== undefined) m.set(k, v);
      }
      m.set("updated_at", Date.now());
    }, "local");
  };

  const remove = (id: string) => {
    doc.transact(() => {
      shapesMap.delete(id);
    }, "local");
  };

  return { shapes: snapshot, upsert, update, remove, shapesMap };
}

function collect(map: Y.Map<Y.Map<unknown>>): Shape[] {
  const out: Shape[] = [];
  map.forEach((m, id) => {
    const s = ymapToShape(id, m);
    if (s) out.push(s);
  });
  return out.sort((a, b) => (a.z ?? 0) - (b.z ?? 0));
}
