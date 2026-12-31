import { useState } from "react";
import { submitBug } from "./api.js";
import Steps from "./Steps.jsx";
import SubmitForm from "./SubmitForm.jsx";

export default function App() {
  const [file, setFile] = useState(null);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null); // null | {kind: "queued" | "confirm" | "error"}

  async function send(confirmReplace) {
    setBusy(true);
    setResult(await submitBug(file, description, confirmReplace));
    setBusy(false);
  }

  const queued = result?.kind === "queued";

  return (
    <div className="shell">
      <header>
        <span className="brand">SANGRA_X</span>
        <span>A coding agent that proves a bug before it fixes it</span>
      </header>
      <Steps current={queued ? 1 : 0} />
      <main>
        {queued ? (
          <section>
            <h1>Run {result.runId} is queued</h1>
            <p>Your project and bug description are saved.</p>
            <p className="hint">The search agent isn't built yet, so the run stays queued for now.</p>
            <button className="quiet" onClick={() => setResult(null)}>Back to the form</button>
          </section>
        ) : (
          <section>
            <h1>Submit a bug</h1>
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
