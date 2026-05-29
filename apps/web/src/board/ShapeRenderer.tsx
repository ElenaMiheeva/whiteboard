/**
 * Чисто отрисовочный компонент. Принимает Shape, рендерит соответствующий Konva-узел.
 * Не знает про CRDT/Yjs — все апдейты идут через onChange.
 */
import { Arrow, Ellipse, Group, Line, Rect, Text } from "react-konva";
import type { KonvaEventObject } from "konva/lib/Node";
import type { Shape } from "@whiteboard/shared";

interface Props {
  shape: Shape;
  isSelected: boolean;
  onSelect: (id: string) => void;
  onChange: (patch: Partial<Shape>) => void;
  draggable: boolean;
}

export function ShapeRenderer({ shape, isSelected, onSelect, onChange, draggable }: Props): JSX.Element {
  const common = {
    id: shape.id,
    x: shape.x,
    y: shape.y,
    rotation: shape.rotation ?? 0,
    draggable,
    onClick: () => onSelect(shape.id),
    onTap: () => onSelect(shape.id),
    onDragEnd: (e: KonvaEventObject<DragEvent>) =>
      onChange({ x: e.target.x(), y: e.target.y() }),
    stroke: isSelected ? "#7c3aed" : (shape.stroke ?? "#1e293b"),
    strokeWidth: isSelected ? 2 : (shape.strokeWidth ?? 1),
  };

  switch (shape.type) {
    case "rect":
      return (
        <Rect {...common} width={shape.w} height={shape.h} fill={shape.fill} cornerRadius={4} />
      );
    case "ellipse":
      return (
        <Group {...common}>
          <Ellipse
            x={shape.w / 2}
            y={shape.h / 2}
            radiusX={shape.w / 2}
            radiusY={shape.h / 2}
            fill={shape.fill}
            stroke={common.stroke}
            strokeWidth={common.strokeWidth}
          />
        </Group>
      );
    case "line":
      return (
        <Line
          {...common}
          points={shape.points}
          stroke={shape.fill}
          strokeWidth={shape.strokeWidth ?? 2}
          lineCap="round"
        />
      );
    case "arrow":
      return (
        <Arrow
          {...common}
          points={shape.points}
          fill={shape.fill}
          stroke={shape.fill}
          strokeWidth={shape.strokeWidth ?? 2}
          pointerLength={10}
          pointerWidth={10}
        />
      );
    case "pen":
      return (
        <Line
          {...common}
          points={shape.points}
          stroke={shape.fill}
          strokeWidth={shape.strokeWidth ?? 2}
          lineCap="round"
          lineJoin="round"
          tension={0.4}
        />
      );
    case "text":
    case "sticker": {
      // textColor — отдельное поле, чтобы независимо менять фон стикера и цвет шрифта.
      // Fallback на shape.fill для совместимости с уже созданными фигурами.
      const textFill =
        (shape as { textColor?: string }).textColor ??
        (shape.type === "sticker" ? "#1e293b" : shape.fill);
      return (
        <Group {...common}>
          {shape.type === "sticker" && (
            <Rect
              width={shape.w}
              height={shape.h}
              fill={shape.fill}
              cornerRadius={6}
              shadowBlur={6}
              shadowOpacity={0.2}
            />
          )}
          <Text
            text={shape.text}
            x={shape.type === "sticker" ? 8 : 0}
            y={shape.type === "sticker" ? 8 : 0}
            width={shape.w - (shape.type === "sticker" ? 16 : 0)}
            fontSize={shape.fontSize ?? 16}
            fill={textFill}
          />
        </Group>
      );
    }
    default:
      return <Group />;
  }
}
