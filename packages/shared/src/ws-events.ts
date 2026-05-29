/**
 * Zod-схемы control-канала WebSocket. Должны соответствовать
 * apps/api/app/realtime/schemas.py — синхронизация поддерживается snapshot-тестом в CI
 * (см. apps/api/tests/api/test_ws_schemas.py).
 */
import { z } from "zod";

const BoardRole = z.enum(["OWNER", "EDITOR", "VIEWER"]);

// --- client → server ---

export const CursorMoved = z.object({
  type: z.literal("cursor.moved"),
  x: z.number().min(-1_000_000).max(1_000_000),
  y: z.number().min(-1_000_000).max(1_000_000),
});

export const AwarenessSet = z.object({
  type: z.literal("awareness.set"),
  selection: z.array(z.string()).max(200),
  tool: z.string().max(32),
});

export const Ping = z.object({ type: z.literal("ping") });

export const ClientMessage = z.discriminatedUnion("type", [
  CursorMoved,
  AwarenessSet,
  Ping,
]);
export type ClientMessage = z.infer<typeof ClientMessage>;

// --- server → client ---

export const PeerInfo = z.object({
  user_id: z.string().uuid(),
  name: z.string(),
  color: z.string().regex(/^[0-9a-f]{6}$/i),
});

export const Welcome = z.object({
  type: z.literal("welcome"),
  user_id: z.string().uuid(),
  role: BoardRole,
  peers: z.array(PeerInfo),
  snapshot_version: z.number().int().nonnegative(),
});

export const PresenceJoin = z.object({
  type: z.literal("presence.join"),
  user_id: z.string().uuid(),
  name: z.string(),
  color: z.string(),
});

export const PresenceLeave = z.object({
  type: z.literal("presence.leave"),
  user_id: z.string().uuid(),
});

export const PresenceCursor = z.object({
  type: z.literal("presence.cursor"),
  user_id: z.string().uuid(),
  x: z.number(),
  y: z.number(),
});

export const RoleChanged = z.object({
  type: z.literal("role.changed"),
  new_role: BoardRole,
});

export const WsError = z.object({
  type: z.literal("error"),
  code: z.string(),
  message: z.string(),
});

export const ServerMessage = z.discriminatedUnion("type", [
  Welcome,
  PresenceJoin,
  PresenceLeave,
  PresenceCursor,
  RoleChanged,
  WsError,
]);
export type ServerMessage = z.infer<typeof ServerMessage>;
