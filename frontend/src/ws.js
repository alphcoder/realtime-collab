import { useCallback, useEffect, useRef, useState } from "react";

const WS_BASE =
  import.meta.env.VITE_WS_BASE ||
  `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}`;

/**
 * useCollab connects to a board's WebSocket and maintains a live, reconciled
 * copy of the board state plus the presence roster and remote cursors.
 *
 * Returns { board, you, peers, cursors, connected, actions }.
 * Mutations are sent optimistically and reconciled when the server echoes them.
 */
export function useCollab(boardId, name) {
  const [board, setBoard] = useState(null);
  const [you, setYou] = useState(null);
  const [peers, setPeers] = useState([]);
  const [cursors, setCursors] = useState({}); // client_id -> {x, y, color, name}
  const [connected, setConnected] = useState(false);

  const wsRef = useRef(null);
  const retryRef = useRef(0);
  const pingRef = useRef(null);
  const closedRef = useRef(false);

  const send = useCallback((type, payload = {}) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type, payload }));
    }
  }, []);

  // ── reducers for incoming events ───────────────────────────────
  const applyEvent = useCallback((evt) => {
    const { type, payload } = evt;
    switch (type) {
      case "sync":
        setBoard(payload.board);
        if (payload.you) setYou(payload.you);
        break;
      case "presence": {
        const users = payload.users || [];
        setPeers(users);
        setCursors((prev) => {
          const next = {};
          for (const u of users) {
            if (u.cursor_x != null)
              next[u.client_id] = {
                x: u.cursor_x, y: u.cursor_y, color: u.color, name: u.name,
              };
            else if (prev[u.client_id]) next[u.client_id] = prev[u.client_id];
          }
          return next;
        });
        break;
      }
      case "cursor":
        setCursors((prev) => ({
          ...prev,
          [payload.client_id]: {
            ...(prev[payload.client_id] || {}),
            x: payload.x, y: payload.y,
          },
        }));
        break;
      case "card_create":
        setBoard((b) => b && upsertCard(b, payload.card));
        break;
      case "card_update":
      case "card_move":
        setBoard((b) => b && upsertCard(b, payload.card));
        break;
      case "card_delete":
        setBoard((b) =>
          b && { ...b, cards: b.cards.filter((c) => c.id !== payload.id) });
        break;
      case "column_create":
        setBoard((b) =>
          b && { ...b, columns: [...b.columns, payload.column] });
        break;
      default:
        break;
    }
  }, []);

  useEffect(() => {
    closedRef.current = false;

    function connect() {
      const url = `${WS_BASE}/ws/${boardId}?name=${encodeURIComponent(name)}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        retryRef.current = 0;
        pingRef.current = setInterval(() => send("ping"), 15000);
      };
      ws.onmessage = (e) => {
        try {
          applyEvent(JSON.parse(e.data));
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => {
        setConnected(false);
        clearInterval(pingRef.current);
        if (closedRef.current) return;
        // Exponential backoff reconnect (capped at 8s).
        const delay = Math.min(1000 * 2 ** retryRef.current++, 8000);
        setTimeout(connect, delay);
      };
      ws.onerror = () => ws.close();
    }

    connect();
    return () => {
      closedRef.current = true;
      clearInterval(pingRef.current);
      wsRef.current?.close();
    };
  }, [boardId, name, applyEvent, send]);

  // ── public actions (optimistic where it helps UX) ──────────────
  const actions = {
    addCard: (column_id, title) => send("card_create", { column_id, title }),
    updateCard: (id, fields) => send("card_update", { id, ...fields }),
    moveCard: (id, column_id, rank) =>
      send("card_move", { id, column_id, rank }),
    deleteCard: (id) => send("card_delete", { id }),
    addColumn: (title) => send("column_create", { title }),
    moveCursor: (x, y) => send("cursor", { x, y }),
  };

  return { board, you, peers, cursors, connected, actions };
}

function upsertCard(board, card) {
  if (!card) return board;
  const exists = board.cards.some((c) => c.id === card.id);
  const cards = exists
    ? board.cards.map((c) => (c.id === card.id ? card : c))
    : [...board.cards, card];
  return { ...board, cards };
}
