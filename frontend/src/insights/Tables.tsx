import { useState } from "react";
import { fmt, pretty, type Group, type Report, type Peak } from "./data.ts";

type Cell = string | number | null | undefined;
export function Table({
	columns,
	rows,
	select,
}: {
	columns: string[];
	rows: Cell[][];
	select?: (name: string) => void;
}) {
	const [sort, set] = useState({ index: -1, dir: 1 });
	const ordered = rows.slice();
	const keys = new Map<Cell[], string>();
	const counts = new Map<string, number>();
	for (const row of rows) {
		const label = row.join("|");
		const occurrence = counts.get(label) ?? 0;
		keys.set(row, `${label}:${occurrence}`);
		counts.set(label, occurrence + 1);
	}
	if (sort.index >= 0)
		ordered.sort((a, b) => {
			const x = a[sort.index],
				y = b[sort.index];
			if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
			return (
				sort.dir *
				(typeof x === "number" && typeof y === "number"
					? x - y
					: String(x).localeCompare(String(y)))
			);
		});
	return (
		<div className="scroll">
			<table>
				<thead>
					<tr>
						{columns.map((col, i) => (
							<th key={col} title={`Sort by ${col}`}>
								<button
									type="button"
									onClick={() =>
										set({ index: i, dir: sort.index === i ? -sort.dir : 1 })
									}
								>
									{col}
									{sort.index === i ? (sort.dir === 1 ? " ↑" : " ↓") : ""}
								</button>
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{ordered.map((row) => (
						<tr key={keys.get(row)}>
							{row.map((v, i) => (
								<td key={columns[i]}>
									{i === 0 && select ? (
										<button type="button" onClick={() => select(String(v))}>
											{pretty(String(v))}
										</button>
									) : typeof v === "number" ? (
										fmt(v)
									) : (
										(v ?? "—")
									)}
								</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}

export function Values({ items }: { items: Record<string, Cell> }) {
	return (
		<dl>
			{Object.entries(items).map(([key, v]) => (
				<div key={key}>
					<dt>{key}</dt>
					<dd>{typeof v === "number" ? fmt(v) : (v ?? "—")}</dd>
				</div>
			))}
		</dl>
	);
}
function RecordLine({ title, p }: { title: string; p: Peak | null }) {
	return (
		<div className="record">
			<div>
				{title}
				<b>{fmt(p?.seconds, " s")}</b>
			</div>
			{p && (
				<small>
					{p.id} · {p.type} · {p.lane} · {p.movement} · at {p.time_s} s
				</small>
			)}
		</div>
	);
}
export function Overview({ g }: { g: Group }) {
	return (
		<>
			<Values
				items={{
					Active: g.active,
					Incoming: g.incoming,
					Queued: g.queue,
					"Peak queue": `${g.peak_queue} at ${g.peak_at_s} s`,
					"Average queue": g.mean_queue,
					"Growth / min": g.growth_vpm,
					"Current mean wait": fmt(g.current_wait_s, " s"),
					"Current max wait": fmt(g.max_current_s, " s"),
					"Mean stopped": fmt(g.mean_stopped_s, " s"),
					"Median stopped": fmt(g.median_wait_s, " s"),
					"P95 stopped": fmt(g.p95_wait_s, " s"),
					"Average speed": fmt(g.speed_mps, " m/s"),
					"Stop events": g.stops,
					"Arrivals / h": g.arrival_vph,
					Crossings: g.crossed,
					"Throughput / h": g.throughput_vph,
					"Lane occupancy":
						g.occupancy == null ? null : fmt(g.occupancy * 100, "%"),
				}}
			/>
			<RecordLine title="Longest uninterrupted wait" p={g.max_continuous} />
			<RecordLine title="Most cumulative stopped time" p={g.max_cumulative} />
			<p>
				Current waits cover active vehicles. Stopped time includes every
				inserted trip. Rates use 30 simulated seconds, except throughput which
				covers the episode.
			</p>
		</>
	);
}

export function Breakdown({
	groups,
	select,
}: {
	groups: Record<string, Group>;
	select: (id: string) => void;
}) {
	return (
		<>
			<p>Select a row label to inspect it. Select a heading to sort.</p>
			<Table
				columns={[
					"Group",
					"Queue",
					"Peak",
					"At s",
					"Max now s",
					"Record s",
					"P95 s",
					"Active",
					"Incoming",
					"Mean now s",
					"Speed m/s",
					"Stops",
					"Arrivals/h",
					"Growth/min",
					"Crossed",
					"Throughput/h",
					"Occupancy %",
				]}
				rows={Object.entries(groups).map(([id, g]) => [
					id,
					g.queue,
					g.peak_queue,
					g.peak_at_s,
					g.max_current_s,
					g.max_continuous?.seconds,
					g.p95_wait_s,
					g.active,
					g.incoming,
					g.current_wait_s,
					g.speed_mps,
					g.stops,
					g.arrival_vph,
					g.growth_vpm,
					g.crossed,
					g.throughput_vph,
					g.occupancy == null ? null : g.occupancy * 100,
				])}
				select={select}
			/>
			<p>
				Max now and record are continuous waits. P95 uses cumulative stopped
				time. Occupancy applies to whole incoming lanes.
			</p>
		</>
	);
}

export function Fairness({ r }: { r: Report }) {
	const [kind, filter] = useState("");
	const limits = [
		...r.thresholds.wait_s.map((t) => `wait_${t}`),
		`red_${r.thresholds.red_s}`,
	];
	const events = r.incidents.filter(
		(e) => !kind || kind === `${e.kind}_${e.threshold_s}`,
	);
	return (
		<>
			<h3>Signal service</h3>
			<Table
				columns={[
					"Approach",
					"Red s",
					"Demand red s",
					"Max demand red s",
					"Max red s",
					"Since green s",
					"Waiting green s",
					"Longest now",
					"Wait s",
					"Record s",
					"P95 s",
				]}
				rows={Object.entries(r.fairness).map(([s, v]) => [
					pretty(s),
					v.red_s,
					v.demand_red_s,
					v.max_demand_red_s,
					v.max_red_s,
					v.since_green_s,
					v.waiting_green_s,
					v.longest?.id,
					v.longest?.seconds,
					r.groups.approach[s].max_continuous?.seconds,
					r.groups.approach[s].p95_wait_s,
				])}
			/>
			<h3>Green allocation</h3>
			<Table
				columns={[
					"Approach",
					"Greens",
					"Green s",
					"Share %",
					"Discharged",
					"Per green",
					"Unused s",
					"Used %",
				]}
				rows={Object.entries(r.fairness).map(([s, v]) => [
					pretty(s),
					v.greens,
					v.green_s,
					v.share_pct,
					v.discharged,
					v.per_green,
					v.unused_s,
					v.utilization_pct,
				])}
			/>
			<p>
				Demand red requires a halted incoming vehicle. Green use measures
				incoming presence or entry into the junction. Mean stopped-time
				disparity {fmt(r.disparity_s, " s")}.
			</p>
			<h3>Threshold incidents</h3>
			<Values
				items={Object.fromEntries(
					limits.map((key) => [
						`${pretty(key.replace("_", " > "))} s`,
						r.incident_counts[key] ?? 0,
					]),
				)}
			/>
			<label>
				Show
				<select value={kind} onChange={(e) => filter(e.target.value)}>
					<option value="">All thresholds</option>
					{limits.map((k) => (
						<option key={k} value={k}>
							{pretty(k.replace("_", " > "))} s
						</option>
					))}
				</select>
			</label>
			<p>
				Each uninterrupted excursion counts once per threshold. Showing the
				latest {Math.min(50, events.length)} of {events.length}. Export for all
				incidents.
			</p>
			<Table
				columns={[
					"Approach",
					"Vehicle",
					"Limit s",
					"Start s",
					"End s",
					"Duration s",
				]}
				rows={events
					.slice(-50)
					.reverse()
					.map((e) => [
						e.approach,
						e.vehicle ?? "Demand red",
						e.threshold_s,
						e.start_s,
						e.end_s ?? "Open",
						e.duration_s,
					])}
			/>
		</>
	);
}
