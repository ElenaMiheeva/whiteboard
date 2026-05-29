/**
 * Доменная модель фигуры на доске. Фигуры живут в Yjs Y.Map по ключу id;
 * сервер их не валидирует строго — конфликты разрешает CRDT (см. docs/02_architecture_uml.md §2.3.6).
 */

export type ShapeType = "rect" | "ellipse" | "line" | "arrow" | "pen" | "text" | "sticker";

export interface BaseShape {
  id: string;
  type: ShapeType;
  x: number;
  y: number;
  rotation: number;
  fill: string;
  stroke?: string;
  strokeWidth?: number;
  z: number;
  /** ms — для optimistic UI и tooltip */
  updated_at?: number;
}

export interface RectShape extends BaseShape {
  type: "rect";
  w: number;
  h: number;
}

export interface EllipseShape extends BaseShape {
  type: "ellipse";
  w: number;
  h: number;
}

export interface LineShape extends BaseShape {
  type: "line" | "arrow";
  /** относительные точки от (x,y) */
  points: number[];
}

export interface PenShape extends BaseShape {
  type: "pen";
  points: number[];
}

export interface TextShape extends BaseShape {
  type: "text" | "sticker";
  w: number;
  h: number;
  text: string;
  fontSize: number;
}

export type Shape = RectShape | EllipseShape | LineShape | PenShape | TextShape;

export const DEFAULT_FILL = "#fbbf24";
export const DEFAULT_STROKE = "#1e293b";
