import { Group, Circle, Text } from "react-konva";
import type { PeerCursor } from "./useBoardSync";

export function PresenceCursors({ cursors }: { cursors: Map<string, PeerCursor> }): JSX.Element {
  return (
    <Group listening={false}>
      {Array.from(cursors.values()).map((c) => (
        <Group key={c.user_id} x={c.x} y={c.y}>
          <Circle radius={5} fill={`#${c.color ?? "7c3aed"}`} />
          <Text
            x={10}
            y={4}
            text={c.name ?? c.user_id.slice(0, 6)}
            fontSize={11}
            fill={`#${c.color ?? "7c3aed"}`}
          />
        </Group>
      ))}
    </Group>
  );
}
