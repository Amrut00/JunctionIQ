import type { Side } from "../types.ts";
export type Picked = {
	vehicle?: string;
	approach?: Side;
	lane?: string;
	movement?: string;
	type?: string;
};
export interface Peak {
	id: string;
	seconds: number;
	time_s: number;
	type: string;
	lane: string;
	approach: Side;
	movement: string;
}
export interface Group {
	active: number;
	incoming: number;
	queue: number;
	peak_queue: number;
	peak_at_s: number;
	mean_queue: number | null;
	speed_mps: number | null;
	current_wait_s: number | null;
	max_current_s: number | null;
	max_continuous: Peak | null;
	max_cumulative: Peak | null;
	p95_wait_s: number | null;
	mean_stopped_s: number | null;
	median_wait_s: number | null;
	stops: number;
	arrival_vph: number | null;
	growth_vpm: number | null;
	crossed: number;
	throughput_vph: number | null;
	occupancy: number | null;
}
export interface Allocation {
	red_s: number;
	max_red_s: number;
	since_green_s: number | null;
	demand_red_s: number;
	max_demand_red_s: number;
	waiting_green_s: number;
	greens: number;
	green_s: number;
	unused_s: number;
	discharged: number;
	longest: { id: string; seconds: number } | null;
	share_pct: number | null;
	per_green: number | null;
	utilization_pct: number | null;
}
export type EventRow = {
	op: string;
	approach: string;
	time_s: number;
	value: number;
	duration_s: number | null;
};
export type Trip = {
	id: string;
	type: string;
	approach: string;
	current_lane?: string;
	movement: string;
	speed_mps?: number;
	current_wait_s?: number;
	stopped_s: number;
	stops: number;
	travel_s: number | null;
	status: string;
};
export type Distribution = {
	count: number;
	mean_s: number | null;
	p95_s: number | null;
	max_s: number | null;
};
export interface Report {
	equity: {
		warnings: {
			start_s: number;
			vehicle: string | null;
			approach: string;
			reason: string;
		}[];
		cumulative: Record<string, number>;
		missed: Record<
			string,
			{
				two: number;
				three: number;
				maximum: number;
				zone: number;
				upstream: number;
			}
		>;
		pending: Record<
			string,
			{ current: number; peak: number; vehicle_s: number }
		>;
		residence: Distribution;
		completed_residence: Distribution;
		completed_zone: Distribution;
		insertion: Distribution;
	};
	generation: number;
	controller: string;
	badges?: string[];
	config: { name: string; seed: number; duration: number };
	time_s: number;
	summary: Record<string, number>;
	intersection: Group;
	groups: Record<string, Record<string, Group>>;
	fairness: Record<Side, Allocation>;
	disparity_s: number | null;
	thresholds: { wait_s: number[]; red_s: number };
	incident_counts: Record<string, number>;
	incidents: {
		start_s: number;
		end_s: number | null;
		duration_s: number;
		vehicle: string | null;
		kind: string;
		threshold_s: number;
		approach: string;
	}[];
	utilization_pct: number | null;
	events: EventRow[];
}
export type PointSample = { time_s: number; stage: string } & Record<
	string,
	number | null | string
>;
export function appendSeries(old: PointSample[], incoming: PointSample[]) {
	const last = old.at(-1)?.time_s ?? -1;
	return old.concat(incoming.filter((p) => p.time_s > last)).slice(-7200);
}
export function csv(value: unknown) {
	const rows = ["path,value"];
	function visit(path: string, v: unknown) {
		if (v !== null && typeof v === "object") {
			const entries = Object.entries(v);
			if (entries.length) {
				for (const [k, item] of entries) visit(path ? `${path}.${k}` : k, item);
				return;
			}
		}
		const quote = (s: string) => `"${s.replaceAll('"', '""')}"`;
		rows.push(
			quote(path) +
				"," +
				quote(
					v == null
						? ""
						: typeof v === "object"
							? JSON.stringify(v)
							: String(v),
				),
		);
	}
	visit("", value);
	return rows.join("\r\n");
}
export { duration, fmt } from "./format.ts";
export const pretty = (s: string) =>
	s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export function exportReport(r: Report, format: "json" | "csv") {
	const link = document.createElement("a");
	const blob = new Blob(
		[format === "json" ? JSON.stringify(r, null, 2) : csv(r)],
		{ type: format === "json" ? "application/json" : "text/csv" },
	);
	link.href = URL.createObjectURL(blob);
	link.download =
		"JunctionIQ-" +
		r.config.name +
		"-" +
		r.config.seed +
		"-" +
		r.time_s +
		"." +
		format;
	link.click();
	setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
