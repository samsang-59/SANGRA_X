import { useEffect, useState } from "react";
import { currentRun, submitBug } from "./api.js";
import RunView from "./RunView.jsx";
import Steps from "./Steps.jsx";
import SubmitForm from "./SubmitForm.jsx";

export default function App() {
  const [file, setFile] = useState(null);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null); // null | {kind: "confirm" | "error"}
  const [run, setRun] = useState(undefined); // undefined = still asking, null = no run
  const [offline, setOffline] = useState(false);
  const [showForm, setShowForm] = useState(false); // a new bug while a finished run is open

  async function load() {
    const found = await currentRun();
    setOffline(Boolean(found.offline));
    if (found.offline) return setTimeout(load, 2000);
    setRun(found.run);
    setShowForm(false);
  }
  useEffect(() => { load(); }, []);

  async function send(confirmReplace) {
    setBusy(true);
    const reply = await submitBug(file, description, confirmReplace);
    if (reply.kind === "queued") {
      setResult(null);
      setFile(null);
      setDescription("");
      setShowForm(false);
      setRun({ runId: reply.runId, status: "queued", waitReason: null });
    } else setResult(reply);
    setBusy(false);
  }

  const stage = run?.status === "successful" ? 2 : run && !showForm ? 1 : 0;

  return (
    <div className="shell">
      <header>
        <span className="brand">SANGRA_X</span>
        <span>A coding agent that proves a bug before it fixes it</span>
      </header>
      <Steps current={stage} />
      <main>
        {run === undefined ? (
          <p className="hint" role="status">
            {offline ? "Can't reach the server. Trying again…" : "Looking for your run…"}
          </p>
        ) : run && !showForm ? (
          <RunView run={run} onGone={() => setRun(null)} onNewBug={() => setShowForm(true)}
            onStatus={(status, waitReason) => setRun({ ...run, status, waitReason })} />
        ) : (
          <section>
            <h1>Submit a bug</h1>
            {run && <button className="quiet back" onClick={() => setShowForm(false)}>Back to run {run.runId}</button>}
            {result?.kind === "confirm" ? (
              <div className="confirm" role="alertdialog" aria-labelledby="confirm-title">
                <h2 id="confirm-title">Replace your finished run?</h2>
                <p>Its report and fixed code will be deleted. Download them first if you need them.</p>
                <div className="actions">
                  <button className="danger" disabled={busy} onClick={() => send(true)}>Replace it</button>
                  <button className="quiet" disabled={busy} onClick={() => setResult(null)}>Keep it</button>
                </div>
              </div>
            ) : (
              <SubmitForm {...{ file, setFile, description, setDescription, busy }}
                error={result?.kind === "error" ? result.message : ""} onSubmit={() => send(false)} />
            )}
          </section>
        )}
      </main>
    </div>
  );
}
