"use client";
import type { AppState } from "@/app/net1/page";
import { Panel } from "./ui";
import { fx } from "@/lib/api";

export default function SettingsView({ s }: { s: AppState }) {
  const { health, net, opts } = s;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {/* Backend */}
      <Panel title="Backend & API">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          <dt className="text-dim">Status</dt>
          <dd className="font-mono">{health?.status ?? "—"}</dd>
          <dt className="text-dim">Simulation mode</dt>
          <dd className="font-mono">{health?.simulation_mode ?? "—"}</dd>
          <dt className="text-dim">Models loaded</dt>
          <dd className="font-mono">{health == null ? "—" : health.models_loaded ? "yes" : "no"}</dd>
          <dt className="text-dim">Selected approach</dt>
          <dd className="font-mono">{health?.selected_approach ?? "—"}</dd>
          <dt className="text-dim">Evaluation available</dt>
          <dd className="font-mono">{health == null ? "—" : health.evaluation_available ? "yes" : "no"}</dd>
          <dt className="text-dim">API base</dt>
          <dd className="font-mono text-xs break-all">{process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8077"}</dd>
        </dl>
      </Panel>

      {/* Network */}
      <Panel title="Active network">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          <dt className="text-dim">Network ID</dt>
          <dd className="font-mono">{net?.network_id ?? "—"}</dd>
          <dt className="text-dim">Junctions</dt>
          <dd className="font-mono">{net ? net.nodes.filter((n) => n.type === "junction").length : "—"}</dd>
          <dt className="text-dim">Pipes</dt>
          <dd className="font-mono">{net ? net.links.filter((l) => l.type === "pipe").length : "—"}</dd>
          <dt className="text-dim">Pumps</dt>
          <dd className="font-mono">{net ? net.links.filter((l) => l.type === "pump").length : "—"}</dd>
          <dt className="text-dim">Reservoirs</dt>
          <dd className="font-mono">{net ? net.nodes.filter((n) => n.type === "reservoir").length : "—"}</dd>
          <dt className="text-dim">Tanks</dt>
          <dd className="font-mono">{net ? net.nodes.filter((n) => n.type === "tank").length : "—"}</dd>
          <dt className="text-dim">Pressure sensors</dt>
          <dd className="font-mono">{net?.sensors.pressure.length ?? "—"}</dd>
          <dt className="text-dim">Flow sensors</dt>
          <dd className="font-mono">{net?.sensors.flow.length ?? "—"}</dd>
        </dl>
        {net && (
          <p className="mt-3 text-[11px] text-dim">
            Sensor IDs (pressure): {net.sensors.pressure.join(", ")}
          </p>
        )}
      </Panel>

      {/* Simulation config */}
      <Panel title="Simulation configuration">
        {!opts ? (
          <p className="text-sm text-dim">Loading…</p>
        ) : (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <dt className="text-dim">Report step</dt>
            <dd className="font-mono">{opts.report_step_s / 60} min ({opts.report_step_s} s)</dd>
            <dt className="text-dim">Event start range</dt>
            <dd className="font-mono">{fx(opts.event_start_range_s[0] / 3600, 0)}–{fx(opts.event_start_range_s[1] / 3600, 0)} h</dd>
            <dt className="text-dim">Mismatch levels</dt>
            <dd className="font-mono">{opts.mismatch_levels.map((m) => `${m * 100}%`).join(", ")}</dd>
            <dt className="text-dim">Available approaches</dt>
            <dd className="font-mono text-xs">{opts.approaches.join(", ")}</dd>
          </dl>
        )}
      </Panel>

      {/* Fault classes */}
      <Panel title="Supported fault families">
        {!opts ? (
          <p className="text-sm text-dim">Loading…</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
              <tr><th className="pb-2">Class</th><th className="pb-2">Family</th><th className="pb-2">Locations</th></tr>
            </thead>
            <tbody>
              {opts.classes.map((c) => (
                <tr key={c.id} className="border-t border-line">
                  <td className="py-1.5 font-mono text-xs">{c.id}</td>
                  <td className="py-1.5 text-dim">{c.family}</td>
                  <td className="py-1.5 font-mono text-xs text-dim">
                    {c.locations.length === 0 ? "all" : `${c.locations.length} locations`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      {/* User roles */}
      <Panel title="User roles & permissions">
        <table className="w-full text-sm">
          <thead className="text-left text-[10px] uppercase tracking-wider text-dim">
            <tr><th className="pb-2">Role</th><th className="pb-2">Access</th></tr>
          </thead>
          <tbody>
            {[
              { role: "Operator", access: "Monitor telemetry, run investigations, view diagnoses" },
              { role: "Administrator", access: "All operator access plus configuration and user management" },
              { role: "Facilitator", access: "All access including scenario ground-truth reveal" },
            ].map(({ role, access }) => (
              <tr key={role} className="border-t border-line">
                <td className="py-1.5 font-medium">{role}</td>
                <td className="py-1.5 text-dim text-xs">{access}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-[11px] text-dim">
          Permissions are enforced on the backend. Frontend role display is informational only.
        </p>
      </Panel>

      {/* Disclaimer */}
      <div className="lg:col-span-2 rounded-md border border-line bg-panel/50 px-4 py-3 text-[11px] text-dim">
        Prototype — all results are from EPyT-Flow/EPANET simulations of the Net1 benchmark network with injected model mismatch. Not validated on real utility data. No persistent storage. All scenario data is in-memory and lost on backend restart.
      </div>
    </div>
  );
}
