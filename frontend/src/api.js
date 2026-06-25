// Thin REST wrapper. In dev these go through the Vite proxy to FastAPI.
const BASE = import.meta.env.VITE_API_BASE || "";

export async function createBoard(name = "Untitled board") {
  const res = await fetch(`${BASE}/api/boards`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) throw new Error("Failed to create board");
  return res.json();
}

export async function getBoard(id) {
  const res = await fetch(`${BASE}/api/boards/${id}`);
  if (!res.ok) throw new Error("Board not found");
  return res.json();
}
