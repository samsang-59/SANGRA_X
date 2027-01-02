// The only file that talks to the backend.
export async function submitBug(file, description, confirmReplace) {
  const form = new FormData();
  form.append("project", file);
  form.append("bug_description", description);
  form.append("confirm_replace", String(confirmReplace));

  let response;
  try {
    response = await fetch("/runs", { method: "POST", body: form });
  } catch {
    return { kind: "error", message: OFFLINE };
  }
  const body = await response.json().catch(() => ({}));

  if (response.status === 201) return { kind: "queued", runId: body.runId };
  if (response.status === 409 && body.detail?.includes("confirm_replace")) return { kind: "confirm" };
  if (response.status === 409)
    return { kind: "error", message: "You already have an active run, so a new one can't start yet." };
  if (typeof body.detail === "string") return { kind: "error", message: sentence(body.detail) };
  return { kind: "error", message: OFFLINE };
}

const OFFLINE = "Can't reach the server. Check that it is running on port 8000, then try again.";

const sentence = (text) => text.charAt(0).toUpperCase() + text.slice(1).replace(/\.?$/, ".");

// The user's one run, or null. Used after a refresh.
export async function currentRun() {
  try {
    const response = await fetch("/runs/current");
    if (!response.ok) return { offline: true };
    return { run: (await response.json()).run };
  } catch {
    return { offline: true };
  }
}

export const cancelRun = (runId) => post(`/runs/${runId}/cancel`);

export const retryRun = (runId) => post(`/runs/${runId}/retry`);

// {} if the server did it, else the message to show.
async function post(url) {
  try {
    const response = await fetch(url, { method: "POST" });
    if (response.ok) return {};
    const body = await response.json().catch(() => ({}));
    return { message: typeof body.detail === "string" ? sentence(body.detail) : OFFLINE };
  } catch {
    return { message: OFFLINE };
  }
}

// Live steps. Calls onStep for each one and onEnd once. Returns a function that stops watching.
export function watchRun(runId, { onStep, onEnd, onLink }) {
  let source;
  let timer;
  let last = 0;

  function open() {
    source = new EventSource(`/runs/${runId}/events?after=${last}`);
    source.onopen = () => onLink(true);
    source.addEventListener("step", (event) => {
      last = Number(event.lastEventId);
      onStep(last, JSON.parse(event.data).message);
    });
    source.addEventListener("end", (event) => {
      source.close();
      onEnd(JSON.parse(event.data));
    });
    // lost the server: try again and ask only for what we missed
    source.onerror = () => {
      source.close();
      onLink(false);
      timer = setTimeout(open, 2000);
    };
  }

  open();
  return () => {
    clearTimeout(timer);
    source.close();
  };
}
