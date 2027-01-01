import { duration, fmt } from "./format.ts";
import { memo, useState } from "react";
import {
	pretty,
	type Group,
	type Report,
	type Peak,
} from "./data.ts";

const definitions: Record<string, string> = {
	Queue: "Halted vehicles on full incoming lanes",
	Peak: "Largest simultaneous count in this group",
	"Record s": "Longest uninterrupted wait observed",
	"P95 s":
		"95th percentile for the named interval or cumulative stopped time in a traffic group",
	"Max now s": "Longest active continuous wait",
	"At s": "First time of the peak",
	"Occupancy %": "Vehicle lengths divided by whole lane length",
	"Growth/min": "Queue change over the last 30 simulated seconds, per minute",
	"Demand red s": "Red with at least one queued vehicle",
	"Used %": "Green time with incoming presence or junction entry",
	Zone: "Misses starting within the detection zone",
	Upstream: "Misses starting beyond the detection zone",
};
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
	const [hidden, toggle] = useState<number[]>(() =>
		columns[0] === "Group"
			? columns.flatMap((_, i) => ([0, 1, 2, 4, 6].includes(i) ? [] : [i]))
			: columns.length > 8
				? columns.slice(7).map((_, i) => i + 7)
				: [],
	);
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
		<>
			{columns.length > 6 && (
				<details>
					<summary>
						Columns · {columns.length - hidden.length} of {columns.length}
					</summary>
					<div className="chips">
						{columns.slice(1).map((name, i) => (
							<label key={name}>
								<input
									type="checkbox"
									checked={!hidden.includes(i + 1)}
									onChange={() =>
										toggle(
											hidden.includes(i + 1)
												? hidden.filter((n) => n !== i + 1)
												: [...hidden, i + 1],
										)
									}
								/>
								{name}
							</label>
						))}
					</div>
				</details>
			)}
			{!rows.length ? (
				<p>No matching observations yet.</p>
			) : (
				<div className="scroll">
					<table>
						<thead>
							<tr>
								{columns.map((col, i) => (
									<th
										hidden={hidden.includes(i)}
										key={col}
										title={definitions[col] ?? `Sort by ${col}`}
									>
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
										<td
											hidden={hidden.includes(i)}
											key={columns[i]}
											className={
												typeof v === "number" &&
												((/Wait|now|Record|P95|Demand red/.test(columns[i]) &&
													v > 60) ||
													(columns[i] === "Occupancy %" && v >= 75))
													? "lag"
													: /Peak|Record/.test(columns[i])
														? "historical"
														: ""
											}
											title={
												v == null
													? "Unavailable for this group"
													: String(v) +
														(columns[i].endsWith(" s") ? " seconds" : "")
											}
										>
											{i === 0 && select ? (
												<button type="button" onClick={() => select(String(v))}>
													{pretty(String(v))}
												</button>
											) : typeof v === "number" ? (
												/^(At|Time|Since|Start|End) s$/.test(columns[i]) ? (
													duration(v)
												) : columns[i].endsWith(" s") && v >= 60 ? (
													fmt(v, " s")
												) : (
													fmt(v)
												)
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
			)}
		</>
	);
}

export function Values({ items }: { items: Record<string, Cell> }) {
	return (
		<dl>
			{Object.entries(items).map(([key, v]) => (
				<div key={key}>
					<dt title={definitions[key] ?? key}>{key}</dt>
					<dd
						title={
							v == null
								? "Unavailable"
								: typeof v === "number" && key.endsWith(" (s)")
									? `${v} seconds`
									: undefined
						}
					>
						{typeof v === "number"
							? fmt(v, key.endsWith(" (s)") ? " s" : "")
							: (v ?? "—")}
					</dd>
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
				<b title={p ? `${p.seconds} seconds` : "No observations"}>
					{fmt(p?.seconds, " s")}
				</b>
			</div>
			{p && (
				<small>
					{p.id} · {p.type} · {p.lane} · {p.movement} · at {duration(p.time_s)}
				</small>
			)}
		</div>
	);
}
export const Overview = memo(function Overview({ g }: { g: Group }) {
	return (
		<>
			{g.active === 0 && (
				<p>
					No active vehicles in this selection. Records include earlier trips.
				</p>
			)}
			<Values
				items={{
					Active: g.active,
					Incoming: g.incoming,
					Queued: g.queue,
					"Peak queue": `${g.peak_queue} at ${duration(g.peak_at_s)}`,
					"Average queue": g.mean_queue,
					"Growth / min": g.growth_vpm,
					"Current mean wait (s)": g.current_wait_s,
					"Current max wait (s)": g.max_current_s,
					"Mean stopped (s)": g.mean_stopped_s,
					"Median stopped (s)": g.median_wait_s,
					"P95 stopped (s)": g.p95_wait_s,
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
});

export const Breakdown = memo(function Breakdown({
	groups,
	select,
}: {
	groups: Record<string, Group>;
	select: (id: string) => void;
}) {
	return (
		<>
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
});

export const Fairness = memo(function Fairness({ r }: { r: Report }) {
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
			<h3>Cumulative stopped time · unique vehicles</h3>
			<Values
				items={Object.fromEntries(
					Object.entries(r.equity.cumulative).map(([n, v]) => [
						`Over ${n} s`,
						v,
					]),
				)}
			/>
			<h3>Complete greens missed</h3>
			<Table
				columns={["Origin", "≥2", "≥3", "Most", "Zone", "Upstream"]}
				rows={Object.entries(r.equity.missed).map(([s, v]) => [
					pretty(s),
					v.two,
					v.three,
					v.maximum,
					v.zone,
					v.upstream,
				])}
			/>
			<p>
				First two counts are vehicles. Zone and upstream count opportunities by
				position at green onset.
			</p>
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
			<h3>Signal utilization · Green allocation</h3>
			<p>All approaches · {fmt(r.utilization_pct, "%")} green used</p>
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
				latest {Math.min(50, events.length)} matches in this snapshot. Export
				for all incidents.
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
});
