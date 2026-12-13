import type { RequestForm, RunEvent } from "./types";

export const API = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "http://localhost:8000";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API + path, { headers: { "Content-Type": "application/json" }, ...init });
  } catch {
    throw new Error(`Can't reach the server at ${API}. Check that the backend is running.`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = Array.isArray(body.detail) ? "Check the form fields and try again." : body.detail;
    throw new Error(detail || `Request failed (${res.status}).`);
  }
  return res.json();
}

export const startRun = (form: RequestForm, userId: string) =>
  call<{ id: string }>("/runs", { method: "POST", body: JSON.stringify({ ...form, user_id: userId }) });

export const resumeRun = (id: string, value: unknown) =>
  call<{ ok: boolean }>(`/runs/${id}/resume`, { method: "POST", body: JSON.stringify({ value }) });

export const getPrefs = (userId: string) => call<Record<string, string>>(`/prefs/${userId}`);

/** Opens the event stream from `after`. Closes itself when the run pauses, finishes or fails. */
export function streamEvents(id: string, after: number, onEvent: (e: RunEvent, seq: number) => void,
                             onLost: () => void): () => void {
  const es = new EventSource(`${API}/runs/${id}/events?after=${after}`);
  let ended = false;
  const handle = (msg: MessageEvent) => {
    const ev = JSON.parse(msg.data) as RunEvent;
    onEvent(ev, Number(msg.lastEventId));
    if (ev.type === "pause" || ev.type === "done" || ev.type === "error") {
      ended = true;
      es.close();
    }
  };
  for (const t of ["status", "node", "pause", "done", "error"]) es.addEventListener(t, handle);
  es.onerror = () => {
    if (!ended) { es.close(); onLost(); }
  };
  return () => es.close();
}

export function userId(): string {
  try {
    let id = localStorage.getItem("scout-user");
    if (!id) { id = crypto.randomUUID(); localStorage.setItem("scout-user", id); }
    return id;
  } catch {
    return "anon";
  }
}
