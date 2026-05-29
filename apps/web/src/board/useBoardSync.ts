/**
 * Хук подключения к доске: устанавливает WebSocket к /ws/boards/{id},
 * синхронизирует Y.Doc через стандартный Yjs sync protocol v1, регистрирует
 * presence-канал (JSON) для курсоров других участников.
 *
 * Реконнект: экспоненциальный backoff с джиттером (0.5 → 1 → 2 → 5 → 10 → 30s).
 */
import { useEffect, useRef, useState } from "react";
import * as Y from "yjs";
import { IndexeddbPersistence } from "y-indexeddb";
import * as syncProtocol from "y-protocols/sync";
import * as encoding from "lib0/encoding";
import * as decoding from "lib0/decoding";
import { ServerMessage, type ServerMessage as ServerMsg } from "@whiteboard/shared";

const WS_URL = import.meta.env.VITE_WS_URL ?? "ws://localhost:8000";

export type ConnStatus = "connecting" | "connected" | "reconnecting" | "closed";

export interface PeerCursor {
  user_id: string;
  x: number;
  y: number;
  color?: string;
  name?: string;
}

interface PeerInfo {
  name: string;
  color: string;
}

export interface BoardSync {
  doc: Y.Doc;
  status: ConnStatus;
  peers: Map<string, PeerInfo>;
  cursors: Map<string, PeerCursor>;
  myRole: "OWNER" | "EDITOR" | "VIEWER" | null;
  myUserId: string | null;
  sendCursor: (x: number, y: number) => void;
}

interface Options {
  boardId: string;
  accessToken: string;
}

export function useBoardSync({ boardId, accessToken }: Options): BoardSync {
  const docRef = useRef<Y.Doc>();
  const wsRef = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState<ConnStatus>("connecting");
  const [peers, setPeers] = useState<Map<string, PeerInfo>>(new Map());
  const [cursors, setCursors] = useState<Map<string, PeerCursor>>(new Map());
  const [myRole, setMyRole] = useState<BoardSync["myRole"]>(null);
  const [myUserId, setMyUserId] = useState<string | null>(null);
  const lastCursorSent = useRef<number>(0);
  const reconnectAttempt = useRef(0);

  if (!docRef.current) {
    docRef.current = new Y.Doc();
  }

  useEffect(() => {
    const doc = docRef.current!;
    const persistence = new IndexeddbPersistence(`board:${boardId}`, doc);
    persistence.on("synced", () => {
      // local IndexedDB готова — это до первого WS sync
    });

    let cancelled = false;

    function connect(): void {
      if (cancelled) return;
      setStatus(reconnectAttempt.current === 0 ? "connecting" : "reconnecting");
      const url = `${WS_URL}/ws/boards/${boardId}?token=${encodeURIComponent(accessToken)}`;
      const ws = new WebSocket(url);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onopen = () => {
        reconnectAttempt.current = 0;
        setStatus("connected");
      };

      ws.onmessage = async (e: MessageEvent) => {
        if (typeof e.data === "string") {
          // control channel
          let parsed: ServerMsg;
          try {
            parsed = ServerMessage.parse(JSON.parse(e.data));
          } catch {
            return; // мусор от сервера — игнор
          }
          handleServerMessage(parsed);
          return;
        }
        // binary channel — Yjs sync protocol
        const buf = new Uint8Array(e.data as ArrayBuffer);
        const dec = decoding.createDecoder(buf);
        const enc = encoding.createEncoder();
        // мы шлём всё через message-type 0 (sync); подсказку реализует readSyncMessage
        const messageType = decoding.readVarUint(dec);
        // Yjs sync protocol — вложенное сообщение, тип задан тем же varint
        // здесь у нас фрейм = (sync_type, payload). Чтобы переиспользовать
        // y-protocols/sync, формируем: writeVarUint(sync_type) + readSyncMessage payload.
        encoding.writeVarUint(enc, messageType);
        const payload = decoding.readVarUint8Array(dec);
        encoding.writeVarUint8Array(enc, payload);

        const replyEnc = encoding.createEncoder();
        const replyType = syncProtocol.readSyncMessage(
          decoding.createDecoder(encoding.toUint8Array(enc)),
          replyEnc,
          doc,
          ws,
        );
        if (encoding.length(replyEnc) > 0 && ws.readyState === WebSocket.OPEN) {
          ws.send(encoding.toUint8Array(replyEnc));
        }
        void replyType;
      };

      ws.onclose = () => {
        wsRef.current = null;
        if (cancelled) return;
        // backoff
        const delays = [500, 1_000, 2_000, 5_000, 10_000, 30_000];
        const idx = Math.min(reconnectAttempt.current, delays.length - 1);
        const jitter = Math.random() * 200;
        const delay = delays[idx]! + jitter;
        reconnectAttempt.current += 1;
        setStatus("reconnecting");
        setTimeout(connect, delay);
      };

      ws.onerror = () => {
        // обработается через onclose
      };

      // когда у нас есть локальные изменения, шлём как Update
      const updateHandler = (update: Uint8Array, origin: unknown) => {
        if (origin === ws) return; // пришло от сервера, не циклим
        if (ws.readyState !== WebSocket.OPEN) return;
        const enc = encoding.createEncoder();
        syncProtocol.writeUpdate(enc, update);
        ws.send(encoding.toUint8Array(enc));
      };
      doc.on("update", updateHandler);

      ws.addEventListener("close", () => {
        doc.off("update", updateHandler);
      });
    }

    function handleServerMessage(msg: ServerMsg): void {
      switch (msg.type) {
        case "welcome":
          setMyRole(msg.role);
          setMyUserId(msg.user_id);
          setPeers((prev) => {
            const next = new Map(prev);
            for (const p of msg.peers) {
              next.set(p.user_id, { name: p.name, color: p.color });
            }
            return next;
          });
          break;
        case "presence.join":
          setPeers((prev) => {
            const next = new Map(prev);
            next.set(msg.user_id, { name: msg.name, color: msg.color });
            return next;
          });
          break;
        case "presence.leave":
          setPeers((prev) => {
            const next = new Map(prev);
            next.delete(msg.user_id);
            return next;
          });
          setCursors((prev) => {
            const next = new Map(prev);
            next.delete(msg.user_id);
            return next;
          });
          break;
        case "presence.cursor": {
          setCursors((prev) => {
            const next = new Map(prev);
            const peer = peersRef.current.get(msg.user_id);
            next.set(msg.user_id, {
              user_id: msg.user_id,
              x: msg.x,
              y: msg.y,
              color: peer?.color,
              name: peer?.name,
            });
            return next;
          });
          break;
        }
        case "role.changed":
          setMyRole(msg.new_role);
          break;
        case "error":
          // eslint-disable-next-line no-console
          console.warn("[ws.error]", msg.code, msg.message);
          break;
      }
    }

    connect();

    return () => {
      cancelled = true;
      try {
        wsRef.current?.close();
      } catch {
        /* noop */
      }
      void persistence.destroy();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [boardId, accessToken]);

  // peers ref — чтобы handleServerMessage не сидел на устаревшем замыкании
  const peersRef = useRef(peers);
  useEffect(() => {
    peersRef.current = peers;
  }, [peers]);

  const sendCursor = (x: number, y: number) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const now = performance.now();
    if (now - lastCursorSent.current < 33) return; // ~ 30 Hz
    lastCursorSent.current = now;
    ws.send(JSON.stringify({ type: "cursor.moved", x, y }));
  };

  return {
    doc: docRef.current,
    status,
    peers,
    cursors,
    myRole,
    myUserId,
    sendCursor,
  };
}
