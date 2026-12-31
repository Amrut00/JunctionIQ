import { csv } from "./insights/data.ts";
import type { Options } from "./types.ts";

export function controllerInfo(options: Options, id: string) {
	const entry = options.controllers.find((c) => c.id === id);
	return { id, name: entry?.name ?? id, badges: entry?.badges ?? [] };
}

export type Row = Record<string, number | null>;
export const measures: Record<string, string> = {
	mean_inclusive_s: "Delay per due vehicle (s)",
	queue: "Current queue",
	mean_queue: "Mean queue",
	peak_queue: "Peak queue",
	mean_wait_s: "Mean cumulative wait (s)",
	p95_wait_s: "P95 wait (s)",
	max_wait_s: "Maximum wait (s)",
	crossed: "Crossed",
	throughput_vph: "Throughput (veh/h)",
	pending: "Pending",
	pending_vehicle_s: "Pending vehicle-seconds",
	missed: "Missed greens",
	transition_s: "Transition time (s)",
	fairness_overrides: "Fairness interventions",
	max_demand_red_s: "Maximum demand red (s)",
	observed_red_s: "Observed red (s)",
	deadlines: "Target excursions",
	collisions: "Collisions",
	teleports: "Teleports",
	uncleared: "Uncleared releases",
	unaccounted: "Unaccounted",
	safety_overrides: "Safety overrides",
};
export function delta(k: string, a: number | null, b: number | null) {
	const change = a == null || b == null ? null : b - a;
	const up = k === "crossed" || k === "throughput_vph";
	return {
		change,
		pct: change != null && a ? (100 * change) / a : null,
		up,
		better: change == null || !change ? null : up ? change > 0 : change < 0,
	};
}
export function synchronized(seq: number, times: number[], expected: number) {
	return (
		seq === expected &&
		times.length === 2 &&
		times.every((t) => t === seq * 0.5)
	);
}
export function download(
	value: unknown,
	name: string,
	format: "csv" | "json" = "json",
) {
	const a = document.createElement("a");
	a.href = URL.createObjectURL(
		new Blob([format === "csv" ? csv(value) : JSON.stringify(value)], {
			type: format === "csv" ? "text/csv" : "application/json",
		}),
	);
	a.download = `JunctionIQ-${name}.${format}`;
	a.click();
	setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export const number = (v: number | null | undefined) =>
	v == null ? "—" : String(+v.toFixed(3));
export const signed = (v: number | null) =>
	v == null ? "—" : (v > 0 ? "+" : "") + number(v);
export const readable = (s?: string | null) =>
	s
		? s
				.replaceAll("_", " ")
				.toLowerCase()
				.replace(/^./, (c) => c.toUpperCase())
		: "—";
