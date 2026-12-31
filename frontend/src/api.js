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
