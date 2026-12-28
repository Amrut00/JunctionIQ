import { useEffect, useState, lazy, Suspense } from "react";
import { Activity, FileDown, SlidersHorizontal, X } from "lucide-react";
import type { Session } from "../useSession.ts";
import { sides, type Side } from "../types.ts";
import {
	exportReport,
	fmt,
	pretty,
	type Group,
	type Picked,
	type Report,
	type Trip,
} from "./data.ts";
import { Breakdown, Fairness, Overview, Table, Values } from "./Tables.tsx";
import { Traffic } from "./Traffic.tsx";
import { useRead } from "./fetch.ts";
import "./workspace.css";

const History = lazy(() =>
	import("./History.tsx").then((m) => ({ default: m.History })),
);
const tabs = [
	"Overview",
	"Approaches",
	"Lanes",
	"Movements",
	"Vehicle types",
	"Fairness",
	"History",
	"Traffic",
	"Report",
];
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

function Summary({ r }: { r: Report }) {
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
				{pretty(r.config.name)} · {r.controller} · Seed {r.config.seed}
			</h3>
			<Values
				items={{
					"Elapsed / horizon": `${r.time_s} / ${r.config.duration} s`,
					Scheduled: m.scheduled,
					Inserted: m.departed,
					Pending: m.pending,
					Active: m.active,
					Arrived: m.arrived,
					Unfinished: m.unfinished,
					"Mean stopped": m.departed ? fmt(m.mean_wait_s, " s") : null,
					"Stopped vehicle-s": m.stopped_vehicle_s,
					Collisions: m.collisions,
					Teleports: m.teleports,
					"Green used": fmt(r.utilization_pct, "%"),
				}}
			/>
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
			<Fairness r={r} />
			<h3>Demand log · {r.events.length}</h3>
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
}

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
					"Current wait": fmt(v.current_wait_s, " s"),
					"Stopped total": fmt(v.stopped_s, " s"),
					Stops: v.stops,
					"Travel time": fmt(v.travel_s, " s"),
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
	const report = useRead<Report>(
		!id && !single && !["Traffic", "History"].includes(tab)
			? `/analytics/report?generation=${generation}`
			: "",
		live,
		refresh,
	);
	const trip = useRead<Trip>(
		id ? `/vehicles/${encodeURIComponent(id)}?generation=${generation}` : "",
		live,
		refresh,
		250,
	);
	const group = useRead<Group>(
		single ? `/analytics/group?generation=${generation}&${search}` : "",
		live,
		refresh,
		500,
	);
	const r = report.data,
		dim = dimensions[tab];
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
		const g = single ? group.data : r?.intersection;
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
				{g ? <Overview g={g} /> : <p>Reading metrics…</p>}
			</>
		);
	}
	if (!r) return <p>Reading report…</p>;
	return (
		<>
			<small>Snapshot · {r.time_s} s</small>
			{tab === "Report" ? (
				<Summary r={r} />
			) : tab === "Fairness" ? (
				<Fairness r={r} />
			) : (
				<Breakdown
					key={dim}
					groups={r.groups[dim]}
					select={(name) => choose({ [dim]: name })}
				/>
			)}
		</>
	);
}

export function Workspace({ s }: { s: Session }) {
	const [tab, open] = useState(""),
		[pick, set] = useState<Picked>({});
	const scene = s.scene;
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
	const choose = (p: Picked) => {
		set(p);
		open("Overview");
	};
	const show = (name: string) => {
		set({});
		open(name);
	};
	if (!s.status) return null;
	return (
		<>
			<div className="tools">
				<button type="button" onClick={() => show("Overview")}>
					<Activity />
					Analytics
				</button>
				<button type="button" onClick={() => show("Traffic")}>
					<SlidersHorizontal />
					Traffic
				</button>
				<button type="button" onClick={() => show("Report")}>
					<FileDown />
					Report
				</button>
			</div>
			{tab && (
				<section
					className={`workspace ${pick.vehicle ? "inspection" : ""}`}
					aria-label="Simulation insights"
				>
					<div className="panelTop">
						<h2>
							{pick.vehicle
								? "Vehicle inspection"
								: tab === "Traffic"
									? "Traffic controls"
									: tab === "Report"
										? "Episode report"
										: "Live analytics"}
						</h2>
						<button
							type="button"
							aria-label="Close panel"
							onClick={() => show("")}
						>
							<X />
						</button>
					</div>
					{!pick.vehicle && (
						<div className="chips tabs">
							{tabs.map((t) => (
								<button
									type="button"
									key={t}
									onClick={() => show(t)}
									aria-pressed={tab === t}
								>
									{t}
								</button>
							))}
						</div>
					)}
					<div className="panelContent" key={tab}>
						<Panel s={s} tab={tab} pick={pick} choose={choose} />
					</div>
				</section>
			)}
		</>
	);
}
