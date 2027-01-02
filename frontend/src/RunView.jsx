import { useEffect, useState } from "react";
import { cancelRun, retryRun, watchRun } from "./api.js";

const TITLES = {
  queued: "Waiting to start",
  running: "Working on your run",
  successful: "Search finished",
  failed: "The run failed",
  waiting: "Waiting for you",
};

const HINTS = {
  setup_failed: "This was not caused by your code. Press Retry to continue.",
  more_details: "Adding details isn't built yet. Cancel this run and submit again with a fuller description.",
  ai_unavailable: "Press Retry to continue from where it stopped. If it fails again, wait a few minutes.",
  successful: "Writing a test that proves the bug comes next in the build, so the run stops here for now.",
};

export default function RunView({ run, onStatus, onGone, onNewBug }) {
  const [steps, setSteps] = useState({}); // step number -> message, so nothing shows twice
  const [linked, setLinked] = useState(true);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0); // goes up on Retry, to watch the run again

  useEffect(() => {
    setSteps({});
    return watchRun(run.runId, {
      onStep: (number, message) => setSteps((old) => ({ ...old, [number]: message })),
      onEnd: ({ status, waitReason }) =>
        status === "cancelled" ? onGone() : onStatus(status, waitReason),
      onLink: setLinked,
    });
  }, [run.runId, attempt]);

  async function cancel() {
    const { message } = await cancelRun(run.runId);
    if (message) setProblem(message);
    else onGone();
  }

  async function retry() {
    setProblem("");
    const { message } = await retryRun(run.runId);
    if (message) return setProblem(message);
    onStatus("queued", null);
    setAttempt((n) => n + 1);
  }

  const working = run.status === "queued" || run.status === "running";
  const hint = HINTS[run.waitReason] || HINTS[run.status];

  return (
    <section>
      {/* the first step means the search has begun, even if we last heard "queued" */}
      <h1>{working && Object.keys(steps).length ? TITLES.running : TITLES[run.status]}</h1>
      <p className="hint">Run {run.runId}</p>

      <ol className={`log ${working ? "working" : ""}`} aria-live="polite">
        {Object.entries(steps).map(([number, message]) => <li key={number}>{message}</li>)}
      </ol>

      {!linked && working && <p className="error" role="status">Lost the server. Reconnecting…</p>}
      {hint && <p className="hint">{hint}</p>}
      {problem && <p className="error" role="alert">{problem}</p>}

      <div className="actions">
        {["ai_unavailable", "setup_failed"].includes(run.waitReason) &&
          <button onClick={retry}>Retry</button>}
        {run.status === "waiting" && <button className="danger" onClick={cancel}>Cancel run</button>}
        {(run.status === "successful" || run.status === "failed") && (
          <button onClick={onNewBug}>Submit another bug</button>
        )}
      </div>
    </section>
  );
}
