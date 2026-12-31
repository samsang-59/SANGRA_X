const STEPS = ["Submit", "Search", "Bug test", "Fix", "Deliver"];

export default function Steps({ current }) {
  return (
    <nav aria-label="Progress of your run">
      <ol className="steps">
        {STEPS.map((name, i) => (
          <li key={name} className={i < current ? "done" : i === current ? "now" : ""}
              aria-current={i === current ? "step" : undefined}>
            {name}
          </li>
        ))}
      </ol>
    </nav>
  );
}
