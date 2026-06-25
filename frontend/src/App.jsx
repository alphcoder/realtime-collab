import React, { useEffect, useMemo, useRef, useState } from "react";
import { useCollab } from "./ws.js";

// Pick a board id + display name from the URL (?board=...&name=...) so two
// browser tabs can collaborate on the same board out of the box.
function useSession() {
  return useMemo(() => {
    const q = new URLSearchParams(location.search);
    const board = q.get("board") || "demo";
    const name =
      q.get("name") || `Guest-${Math.random().toString(36).slice(2, 6)}`;
    return { board, name };
  }, []);
}

export default function App() {
  const { board: boardId, name } = useSession();
  const { board, you, peers, cursors, connected, actions } = useCollab(
    boardId,
    name
  );
  const surfaceRef = useRef(null);

  // Throttle cursor broadcasts to ~20/s.
  useEffect(() => {
    const el = surfaceRef.current;
    if (!el) return;
    let last = 0;
    const onMove = (e) => {
      const now = performance.now();
      if (now - last < 50) return;
      last = now;
      const r = el.getBoundingClientRect();
      actions.moveCursor(
        +(((e.clientX - r.left) / r.width) * 100).toFixed(2),
        +(((e.clientY - r.top) / r.height) * 100).toFixed(2)
      );
    };
    el.addEventListener("mousemove", onMove);
    return () => el.removeEventListener("mousemove", onMove);
  }, [actions]);

  if (!board) {
    return <div className="loading">Connecting to “{boardId}”…</div>;
  }

  const columns = [...board.columns].sort((a, b) => a.rank - b.rank);
  const cardsByCol = (colId) =>
    board.cards
      .filter((c) => c.column_id === colId)
      .sort((a, b) => a.rank - b.rank);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          Collab<span>Board</span>
        </div>
        <div className="board-name">{board.name}</div>
        <div className="right">
          <Roster peers={peers} you={you} />
          <span className={`status ${connected ? "on" : "off"}`}>
            {connected ? "live" : "reconnecting…"}
          </span>
        </div>
      </header>

      <main className="surface" ref={surfaceRef}>
        <div className="columns">
          {columns.map((col) => (
            <ColumnView
              key={col.id}
              column={col}
              cards={cardsByCol(col.id)}
              columns={columns}
              actions={actions}
            />
          ))}
          <button
            className="add-column"
            onClick={() => {
              const t = prompt("Column name");
              if (t) actions.addColumn(t);
            }}
          >
            + Column
          </button>
        </div>

        {Object.entries(cursors).map(([id, c]) =>
          id === you?.client_id || c.x == null ? null : (
            <Cursor key={id} cursor={c} />
          )
        )}
      </main>
    </div>
  );
}

function ColumnView({ column, cards, columns, actions }) {
  const [adding, setAdding] = useState(false);
  const [text, setText] = useState("");

  const submit = () => {
    if (text.trim()) actions.addCard(column.id, text.trim());
    setText("");
    setAdding(false);
  };

  const onDrop = (e) => {
    e.preventDefault();
    const cardId = e.dataTransfer.getData("text/card");
    if (cardId) {
      const rank = (cards.at(-1)?.rank ?? 0) + 1;
      actions.moveCard(cardId, column.id, rank);
    }
  };

  return (
    <section
      className="column"
      onDragOver={(e) => e.preventDefault()}
      onDrop={onDrop}
    >
      <div className="column-head">
        <span>{column.title}</span>
        <span className="count">{cards.length}</span>
      </div>
      <div className="cards">
        {cards.map((card) => (
          <CardView key={card.id} card={card} actions={actions} />
        ))}
      </div>
      {adding ? (
        <div className="composer">
          <textarea
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder="Card title…"
          />
          <div className="composer-actions">
            <button onClick={submit}>Add</button>
            <button className="ghost" onClick={() => setAdding(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button className="add-card" onClick={() => setAdding(true)}>
          + Add card
        </button>
      )}
    </section>
  );
}

function CardView({ card, actions }) {
  return (
    <article
      className="card"
      draggable
      onDragStart={(e) => e.dataTransfer.setData("text/card", card.id)}
    >
      <div className="card-title">{card.title}</div>
      {card.description && <p className="card-desc">{card.description}</p>}
      <button
        className="card-del"
        title="Delete"
        onClick={() => actions.deleteCard(card.id)}
      >
        ×
      </button>
    </article>
  );
}

function Roster({ peers, you }) {
  return (
    <div className="roster">
      {peers.map((p) => (
        <span
          key={p.client_id}
          className="avatar"
          style={{ background: p.color }}
          title={p.client_id === you?.client_id ? `${p.name} (you)` : p.name}
        >
          {p.name.slice(0, 1).toUpperCase()}
        </span>
      ))}
    </div>
  );
}

function Cursor({ cursor }) {
  return (
    <div
      className="cursor"
      style={{ left: `${cursor.x}%`, top: `${cursor.y}%`, color: cursor.color }}
    >
      <svg viewBox="0 0 24 24" width="18" height="18">
        <path
          fill="currentColor"
          d="M5 3l16 8-7 2-2 7-7-17z"
          stroke="white"
          strokeWidth="1"
        />
      </svg>
      <span className="cursor-label" style={{ background: cursor.color }}>
        {cursor.name}
      </span>
    </div>
  );
}
