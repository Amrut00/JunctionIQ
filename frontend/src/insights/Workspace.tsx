import { duration, fmt } from "./format.ts";
import { useCallback, memo, useEffect, useState, lazy, Suspense } from "react";
import { FileDown, X } from "lucide-react";
import { Badges } from "../Badges.tsx";
import type { Session } from "../useSession.ts";
import { sides, type Side } from "../types.ts";
import {
	exportReport,
	pretty,
	type Group,
	type Picked,
	type Report,
	type Trip,
} from "./data.ts";
import { Breakdown, Fairness, Overview, Table, Values } from "./Tables.tsx";
import { Traffic } from "./Traffic.tsx";
import { useRead, useSeries } from "./fetch.ts";
import "./workspace.css";

import { Sidebar } from "../Sidebar.tsx";
import { Diagnostics } from "../Diagnostics.tsx";
const History = lazy(() =>
	import("./History.tsx").then((m) => ({ default: m.History })),
);
function QueueTrend({
	generation,
	live,
	refresh,
}: {
	generation: number;
	live: boolean;
	refresh: number;
}) {
	const { samples, error } = useSeries(generation, live, refresh);
	if (error) return <p role="status">{error}</p>;
	if (!samples.length)
		return <p>Queue history appears after playback starts.</p>;
	const end = samples.at(-1)?.time_s ?? 0;
	const points = samples
		.filter((p) => p.time_s > end - 120)
		.filter((_, i, a) => i % 10 === 0 || i === a.length - 1);
	const bars = points.map((p) => ({
		time: p.time_s,
		count: sides.reduce((n, side) => n + Number(p[side] ?? 0), 0),
	}));
	const peak = Math.max(...bars.map((b) => b.count), 1);
	return (
		<>
			<h3>Queue trend · {bars.at(-1)?.count} vehicles</h3>
			<div className="queueTrend">
				{bars.map((b) => (
					<div
						key={b.time}
						style={{ height: `${(100 * b.count) / peak}%` }}
						title={`${b.time} s · ${b.count} queued`}
					/>
				))}
			</div>
			<div className="flex justify-between">
				<small>{duration(points[0].time_s)}</small>
				<small>{duration(end)}</small>
			</div>
		</>
	);
}
const groups = {
	Traffic: ["Approaches", "Lanes", "Movements", "Vehicle types", "Overview"],
	History: ["History"],
	Fairness: ["Fairness", "Warnings"],
	Report: ["Report"],
};
const defaultWidths = [29, 36, 45, 36];
const views = ["Overview", "Decisions", "Analytics", "Controls"];
const dimensions: Record<string, string> = {
	Approaches: "approach",
	Lanes: "lane",
	Movements: "movement",
	"Vehicle types": "type",
};
const filters = {
	approach: sides,
	lane: sides.flatMap((s) => [0, 1, 2].map((i) => `${s}_in_${i}`)),
	movement: ["left", "straight", "right", "uturn"],
	type: ["car", "motorcycle", "auto", "bus", "truck"],
};

const Summary = memo(function Summary({ r }: { r: Report }) {
	const m = r.summary;
	return (
		<>
			<div className="chips">
				<button type="button" onClick={() => exportReport(r, "json")}>
					<FileDown /> JSON
				</button>
				<button type="button" onClick={() => exportReport(r, "csv")}>
					<FileDown /> CSV
				</button>
			</div>
			<h3>
				Simulation configuration · {pretty(r.config.name)} · {r.controller}{" "}
				<Badges labels={r.badges} /> · Seed {r.config.seed}
			</h3>
			<Values
				items={{
					"Elapsed / horizon": `${duration(r.time_s)} / ${duration(r.config.duration)}`,
					Generation: r.generation,
					Controller: r.controller,
				}}
			/>
			<h3>Demand and throughput</h3>
			<Values
				items={{
					Scheduled: m.scheduled,
					Inserted: m.departed,
					Pending: m.pending,
					Active: m.active,
					Arrived: m.arrived,
					Unfinished: m.unfinished,
					Crossings: m.crossed,
					"Throughput / h": m.throughput_vph,
				}}
			/>
			<Table
				columns={["Approach", "Pending", "Peak", "Vehicle-seconds"]}
				rows={Object.entries(r.equity.pending).map(([k, v]) => [
					pretty(k),
					v.current,
					v.peak,
					v.vehicle_s,
				])}
			/>
			<h3>Waiting and delay</h3>
			<Values
				items={{
					"Mean stopped (s)": r.intersection.mean_stopped_s,
					"Median stopped (s)": r.intersection.median_wait_s,
					"P95 stopped (s)": r.intersection.p95_wait_s,
				}}
			/>
			<Table
				columns={["Interval", "Count", "Mean s", "P95 s", "Max s"]}
				rows={Object.entries({
					"Approach to date": r.equity.residence,
					"Approach complete": r.equity.completed_residence,
					"Zone complete": r.equity.completed_zone,
					"Insertion complete": r.equity.insertion,
				}).map(([k, v]) => [k, v.count, v.mean_s, v.p95_s, v.max_s])}
			/>
			<p>
				{r.equity.residence.count - r.equity.completed_residence.count}{" "}
				incomplete approaches included to date. Pending delays are still
				accruing for {m.pending} requests. Residence includes moving time.
			</p>
			<Values
				items={{
					"Stopped vehicle-s": m.stopped_vehicle_s,
					"Pending delay so far (vehicle-s)": m.pending_delay_s,
					"Inclusive delay (vehicle-s)": m.inclusive_delay_s,
				}}
			/>
			<h3>Queue and congestion</h3>
			<Overview g={r.intersection} />
			<h3>Peak queues</h3>
			{Object.entries(r.groups).map(([section, groups]) => (
				<details key={section}>
					<summary>{pretty(section)}</summary>
					<Table
						columns={["Group", "Peak", "At s"]}
						rows={Object.entries(groups).map(([id, v]) => [
							id,
							v.peak_queue,
							v.peak_at_s,
						])}
					/>
				</details>
			))}
			<h3>Fairness and starvation</h3>
			<Fairness r={r} />
			<h3>Safety and accounting</h3>
			<Values
				items={{
					Collisions: m.collisions,
					Teleports: m.teleports,
					Unaccounted: m.unaccounted,
				}}
			/>
			<h3>Runtime traffic events · {r.events.length}</h3>
			<Table
				columns={["Time s", "Approach", "Change", "Value", "Duration s"]}
				rows={r.events.map((e) => [
					e.time_s,
					e.approach,
					e.op,
					e.value,
					e.duration_s,
				])}
			/>
		</>
	);
});

function Inspection({ v }: { v: Trip }) {
	return (
		<>
			<h3>
				{v.id} · {pretty(v.status)}
			</h3>
			<Values
				items={{
					Class: pretty(v.type),
					Origin: pretty(v.approach),
					"Current lane": v.current_lane,
					Movement: pretty(v.movement),
					Speed: v.speed_mps == null ? null : fmt(v.speed_mps * 3.6, " km/h"),
					"Current wait (s)": v.current_wait_s,
					"Stopped total (s)": v.stopped_s,
					Stops: v.stops,
					"Travel time (s)": v.travel_s,
				}}
			/>
			{v.status === "arrived" && (
				<p>Trip completed. Final trip statistics are retained.</p>
			)}
		</>
	);
}

function Panel({
	s,
	tab,
	pick,
	choose,
}: {
	s: Session;
	tab: string;
	pick: Picked;
	choose: (p: Picked) => void;
}) {
	const generation = s.status?.generation ?? 0;
	const live = s.status?.state === "running";
	const refresh = live ? 0 : (s.status?.time_s ?? 0);
	const id = pick.vehicle;
	const search = new URLSearchParams(pick).toString();
	const single = tab === "Overview" && !!search && !id;
	const dim = dimensions[tab];
	const select = useCallback(
		(name: string) => choose({ [dim]: name }),
		[choose, dim],
	);
	const report = useRead<Report>(
		!id && tab === "Report"
			? `/analytics/report?generation=${generation}`
			: !id && (dim || tab === "Warnings" || tab === "Fairness")
				? `/analytics/view?generation=${generation}&dimension=${dim ?? "fairness"}`
				: "",
		live,
		refresh,
		tab === "Report" ? 1500 : 220,
	);
	const trip = useRead<Trip>(
		id ? `/vehicles/${encodeURIComponent(id)}?generation=${generation}` : "",
		live,
		refresh,
		250,
	);
	const group = useRead<Group & { time_s: number }>(
		!id && tab === "Overview"
			? `/analytics/group?generation=${generation}&${search}`
			: "",
		live,
		refresh,
		220,
	);
	const r = report.data;
	function stamp(t: number | undefined) {
		if (t == null) return null;
		const behind = (s.frame?.time_s ?? 0) - t;
		return (
			<small data-snapshot={t} title={`${t} s`}>
				Analytics · {duration(t)}{" "}
				{behind > Math.max(2, (s.status?.speed ?? 1) * 0.35) && (
					<span className="lag"> · {behind.toFixed(1)} s behind</span>
				)}
			</small>
		);
	}
	const error = trip.error || group.error || report.error;
	if (error) return <p role="alert">{error}</p>;
	if (id)
		return trip.data ? <Inspection v={trip.data} /> : <p>Reading vehicle…</p>;
	if (tab === "Traffic")
		return (
			<Traffic
				generation={generation}
				now={s.frame?.time_s ?? 0}
				live={live}
				pending={s.stats?.pending ?? 0}
				restart={() => s.send("restart")}
				finished={s.status?.state === "finished"}
				disabled={!s.frame || s.frame.state === "finished"}
			/>
		);
	if (tab === "History")
		return (
			<Suspense fallback={<p>Loading charts…</p>}>
				<History generation={generation} live={live} refresh={refresh} />
			</Suspense>
		);
	if (tab === "Overview") {
		const g = group.data;
		return (
			<>
				{s.scene.source && (
					<p>
						Click a vehicle or incoming lane. Shift-click a lane for its
						approach.
					</p>
				)}
				{s.scene.source && (
					<div className="fields">
						{Object.entries(filters).map(([k, values]) => {
							const key = k as keyof Picked;
							return (
								<label key={key}>
									{pretty(k)}
									<select
										aria-label={`Filter ${k}`}
										value={pick[key] ?? ""}
										onChange={(e) => {
											const next = { ...pick },
												value = e.target.value;
											if (key === "approach") delete next.lane;
											if (key === "lane" && value)
												next.approach = value.split("_")[0] as Side;
											if (value) Object.assign(next, { [key]: value });
											else delete next[key];
											choose(next);
										}}
									>
										<option value="">All</option>
										{values
											.filter(
												(v) =>
													s.status?.network !== "legacy" ||
													(v !== "auto" && v !== "uturn"),
											)
											.filter(
												(v) =>
													k !== "lane" ||
													!pick.approach ||
													v.startsWith(pick.approach),
											)
											.map((v) => (
												<option value={v} key={v}>
													{pretty(v)}
												</option>
											))}
									</select>
								</label>
							);
						})}
					</div>
				)}
				{single && (
					<button type="button" onClick={() => choose({})}>
						Clear filters
					</button>
				)}
				{stamp(g?.time_s)}
				{g ? <Overview g={g} /> : <p>Reading metrics…</p>}
			</>
		);
	}
	if (!r) return <p>Reading report…</p>;
	return (
		<>
			{stamp(r.time_s)}
			{tab === "Approaches" && (
				<QueueTrend generation={generation} live={live} refresh={refresh} />
			)}
			{tab === "Report" ? (
				<Summary r={r} />
			) : tab === "Warnings" ? (
				<>
					<h3>Active warnings · {r.equity.warnings.length}</h3>
					<p>
						Diagnostic only. Conditions stay listed until cleared. Cumulative
						warnings clear on departure.
					</p>
					<Table
						columns={["Condition", "Since s", "Approach", "Vehicle"]}
						rows={r.equity.warnings.map((w) => [
							w.reason,
							w.start_s,
							w.approach,
							w.vehicle,
						])}
					/>
				</>
			) : tab === "Fairness" ? (
				<Fairness r={r} />
			) : (
				<Breakdown key={dim} groups={r.groups[dim]} select={select} />
			)}
		</>
	);
}

export function Workspace({ s }: { s: Session }) {
	const [tab, open] = useState(s.expanded ? "Approaches" : ""),
		[pick, set] = useState<Picked>({});
	const scene = s.scene;
	const mode =
		tab === "" ? 0 : tab === "Decision" ? 1 : tab === "Traffic" ? 3 : 2;
	const [widths, update] = useState(() =>
		defaultWidths.map((fallback, index) => {
			try {
				const value = Number(localStorage.getItem(`junctioniq.dock.${index}`));
				return value >= 26 && value <= 68 ? value : fallback;
			} catch {
				return fallback;
			}
		}),
	);
	const width = widths[mode];
	useEffect(() => {
		const timer = setTimeout(() => {
			try {
				localStorage.setItem(`junctioniq.dock.${mode}`, String(width));
			} catch {
				/* Browser storage may be disabled. */
			}
		}, 150);
		return () => clearTimeout(timer);
	}, [mode, width]);
	function resize(value: number) {
		update((old) =>
			old.map((w, i) =>
				i === mode ? Math.min(68, Math.max(26, Math.round(value))) : w,
			),
		);
	}
	useEffect(() => {
		scene.workspace = (name) => {
			set({});
			open(name === "hide" ? "" : name);
		};
		return () => {
			scene.workspace = undefined;
		};
	}, [scene]);
	useEffect(() => {
		scene.onSelect = (p) => {
			set(p);
			open("Overview");
		};
		return () => {
			scene.onSelect = undefined;
		};
	}, [scene]);
	useEffect(() => {
		scene.highlight(Object.keys(pick).length ? pick : undefined);
		return () => scene.highlight();
	}, [scene, pick]);
	const choose = useCallback((p: Picked) => {
		set(p);
		open("Overview");
	}, []);
	const show = (name: string) => {
		if (!name) s.expand(false);
		set({});
		open(name);
	};
	const current = Object.entries(groups).find(([, list]) => list.includes(tab));
	const select = (name: string) => {
		s.expand(false);
		show(name);
	};
	return (
		<>
			<button
				type="button"
				className="splitHandle"
				aria-label="Resize sidebar with arrow keys or drag"
				title="Drag to resize · double-click to reset"
				onDoubleClick={() => resize(defaultWidths[mode])}
				onKeyDown={(e) => {
					if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
						e.preventDefault();
						resize(width + (e.key === "ArrowLeft" ? 2 : -2));
					}
				}}
				onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
				onPointerMove={(e) => {
					if (e.currentTarget.hasPointerCapture(e.pointerId)) {
						const rect = e.currentTarget.parentElement?.getBoundingClientRect();
						if (rect) resize(((rect.right - e.clientX) * 100) / rect.width);
					}
				}}
			/>
			<div
				className={s.expanded ? "dock wide" : "dock"}
				style={{ "--dock": `${width}%` } as React.CSSProperties}
			>
				<div className="dockNav">
					{views.map((name, i) => (
						<button
							type="button"
							key={name}
							aria-pressed={i === mode}
							onClick={() =>
								select(["", "Decision", "Approaches", "Traffic"][i])
							}
						>
							{name}
						</button>
					))}
				</div>
				{mode === 0 ? (
					<Sidebar
						inspect={(approach) => scene.onSelect?.({ approach })}
						warnings={() => show("Warnings")}
						f={s.frame}
						stats={s.stats}
					/>
				) : mode === 1 ? (
					s.frame ? (
						<Diagnostics s={s} f={s.frame} />
					) : (
						<p>Waiting for simulation…</p>
					)
				) : (
					s.status && (
						<section
							className={s.expanded ? "workspace expanded" : "workspace"}
							aria-label="Simulation insights"
						>
							<div className="panelTop">
								<h2>
									{pick.vehicle
										? "Vehicle inspection"
										: mode === 3
											? "Traffic controls"
											: "Live analytics"}
								</h2>
								<button
									type="button"
									className="ml-auto mr-2"
									onClick={() => s.expand(!s.expanded)}
								>
									{s.expanded ? "Split view" : "Expand"}
								</button>
								<button
									type="button"
									aria-label="Close panel"
									onClick={() => select("")}
								>
									<X />
								</button>
							</div>
							{current && !pick.vehicle && (
								<div className="chips tabs">
									{Object.entries(groups).map(([label, list]) => (
										<button
											type="button"
											key={label}
											onClick={() => show(list[0])}
											aria-pressed={label === current[0]}
										>
											{label}
										</button>
									))}
									{current[1].length > 1 && (
										<select
											className="ml-auto"
											aria-label="Breakdown"
											value={tab}
											onChange={(e) => show(e.target.value)}
										>
											{current[1].map((t) => (
												<option key={t} value={t}>
													{t === "Overview" ? "Custom filters" : t}
												</option>
											))}
										</select>
									)}
								</div>
							)}
							<div className="panelContent" key={tab}>
								<Panel s={s} tab={tab} pick={pick} choose={choose} />
							</div>
						</section>
					)
				)}
			</div>
		</>
	);
}
