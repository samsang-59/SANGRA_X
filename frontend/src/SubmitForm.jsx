import { useState } from "react";

const MAX_BYTES = 20 * 1024 * 1024;

export default function SubmitForm({ file, setFile, description, setDescription, busy, error, onSubmit }) {
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState("");

  function choose(picked) {
    if (!picked) return;
    if (!picked.name.toLowerCase().endsWith(".zip")) return setProblem("Choose a .zip file.");
    if (picked.size > MAX_BYTES) return setProblem("That ZIP is larger than 20 MB.");
    setProblem("");
    setFile(picked);
  }

  function submit(event) {
    event.preventDefault();
    if (!file) return setProblem("Add your project ZIP first.");
    if (!description.trim()) return setProblem("Describe the bug first.");
    setProblem("");
    onSubmit();
  }

  return (
    <form onSubmit={submit} noValidate>
      <label
        className={`drop ${over ? "over" : ""} ${file ? "filled" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]); }}
      >
        <input type="file" accept=".zip" onChange={(e) => choose(e.target.files[0])} />
        {file ? (
          <>
            <code>{file.name}</code>
            <span>{Math.max(1, Math.round(file.size / 1024))} KB. Click to choose another.</span>
          </>
        ) : (
          <>
            <strong>Drop your project ZIP here</strong>
            <span>Java Maven project, up to 20 MB. Or click to browse.</span>
          </>
        )}
      </label>

      <label className="field" htmlFor="bug">What goes wrong?</label>
      <textarea id="bug" rows={5} maxLength={5000} value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Login fails with a correct password when the email has capital letters." />
      <p className="hint">Say what you did, what you expected and what happened. {description.length}/5000</p>

      {(problem || error) && <p className="error" role="alert">{problem || error}</p>}

      <div className="actions">
        <button type="submit" disabled={busy}>{busy ? "Uploading…" : "Find the bug"}</button>
        <span className="hint">Later, parts of your code are sent to AI providers.</span>
      </div>
    </form>
  );
}
