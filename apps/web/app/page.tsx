import { getSystemStatus, type ServiceState } from "@/lib/status";

export const dynamic = "force-dynamic";

const STATE_LABEL: Record<ServiceState, string> = {
  up: "Up",
  degraded: "Needs attention",
  down: "Down",
  unknown: "Not checked",
};

export default async function Home() {
  const status = await getSystemStatus();
  const failing = status.services.filter((s) => s.state !== "up").length;
  const total = status.services.length;

  return (
    <main className="page">
      <p className="product">Enterprise RAG Assistant</p>

      <h1 className="headline">
        {status.allUp
          ? "The local stack is ready."
          : failing === 1
            ? "1 of " + total + " checks needs attention."
            : failing + " of " + total + " checks need attention."}
      </h1>

      <ul className="services">
        {status.services.map((service) => (
          <li key={service.name} className="service">
            <span className={`state state-${service.state}`}>
              <span className="dot" aria-hidden="true" />
              {STATE_LABEL[service.state]}
            </span>
            <div>
              <h2 className="service-name">{service.name}</h2>
              <p className="service-detail">{service.detail}</p>
            </div>
          </li>
        ))}
      </ul>

      <p className="actions">
        <a className="button" href="/chat">
          Open chat
        </a>
        {" "}
        <a className="button button-quiet" href="/documents">
          Manage documents
        </a>
      </p>

      <p className="footer">
        Checked at {new Date(status.checkedAt).toLocaleTimeString("en-GB")}.{" "}
        <a href="/">Check again</a>
      </p>
    </main>
  );
}
