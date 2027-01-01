import { memo, useEffect, useRef, useState } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { sides } from "../types.ts";
import { duration } from "./format.ts";
import { pretty, type PointSample } from "./data.ts";
import { useSeries } from "./fetch.ts";

const colors = ["#34eda3", "#62baff", "#ef91be", "#c69fff"];
const charts = [
	{ title: "Incoming queue · vehicles", fields: [...sides] },
	{ title: "Continuous wait · seconds", fields: ["mean_s", "max_s"] },
	{ title: "Cumulative crossings", fields: ["crossed"] },
	{
		title: "Rolling rates · vehicles / h",
		fields: ["arrivals_vph", "discharge_vph"],
	},
	{
		title: "Allocated green · cumulative seconds",
		fields: sides.map((s) => `${s}_green`),
	},
];
function Plot({
	points,
	chart,
}: {
	points: PointSample[];
	chart: (typeof charts)[number];
}) {
	const [large, expand] = useState(false);
	const height = large ? 370 : 176;
	const ref = useRef<HTMLDivElement>(null),
		plot = useRef<uPlot | null>(null);
	useEffect(() => {
		const host = ref.current;
		if (!host) return;
		const axis = {
			stroke: "#a8b6c9",
			grid: { stroke: "#2a3644" },
			ticks: { show: false },
			font: "11px sans-serif",
		};
		const graph = new uPlot(
			{
				width: host.clientWidth,
				height,
				padding: [10, 12, 0, 0],
				scales: {
					x: { time: false },
					y: {
						range: (_, low, high) => [
							Math.min(0, low),
							Math.max(1, high * 1.07),
						],
					},
				},
				axes: [
					{ ...axis, size: 26, label: "Simulation time (s)", labelSize: 20 },
					{ ...axis, size: 48 },
				],
				cursor: { drag: { x: false, y: false } },
				series: [
					{ label: "Time (s)" },
					...chart.fields.map((field, i) => ({
						label: pretty(field.replace("_green", "")),
						stroke: colors[i],
						width: 1.7,
						points: { show: false },
					})),
				],
			},
			undefined,
			host,
		);
		plot.current = graph;
		const resize = new ResizeObserver(() =>
			graph.setSize({ width: host.clientWidth, height }),
		);
		resize.observe(host);
		return () => {
			resize.disconnect();
			graph.destroy();
			plot.current = null;
		};
	}, [chart, height]);
	useEffect(() => {
		const data = [
			points.map((p) => p.time_s),
			...chart.fields.map((k) => points.map((p) => p[k] as number | null)),
		];
		if (ref.current)
			plot.current?.setSize({ width: ref.current.clientWidth, height });
		plot.current?.setData(data as uPlot.AlignedData);
	}, [chart, points, height]);
	return (
		<>
			<h3>
				<button
					type="button"
					aria-expanded={large}
					onClick={() => expand(!large)}
				>
					{large ? "Collapse" : "Expand"} · {chart.title}
				</button>
			</h3>
			<div className="plot" ref={ref} />
		</>
	);
}
export const History = memo(function History({
	generation,
	live,
	refresh,
}: {
	generation: number;
	live: boolean;
	refresh: number;
}) {
	const { samples, error } = useSeries(generation, live, refresh);
	const [range, set] = useState(300);
	const now = samples.at(-1)?.time_s ?? 0;
	const start = Math.max(0, now - range);
	const visible = samples.filter((p) => p.time_s >= start);
	const runs: { stage: string; start: number; end: number }[] = [];
	for (const p of visible) {
		const last = runs.at(-1);
		if (last?.stage === p.stage) last.end = p.time_s;
		else
			runs.push({
				stage: p.stage,
				start: Math.max(start, p.time_s - 0.5),
				end: p.time_s,
			});
	}
	return (
		<>
			<div className="chips">
				{[
					[60, "60 seconds"],
					[300, "5 minutes"],
					[3600, "Entire episode"],
				].map(([n, label]) => (
					<button
						type="button"
						key={n}
						aria-pressed={range === n}
						onClick={() => set(Number(n))}
					>
						{label}
					</button>
				))}
			</div>
			<p>
				{error ||
					"Simulation time " +
						duration(start) +
						" – " +
						duration(now) +
						" · " +
						visible.length +
						" samples"}
			</p>
			{visible.length < 2 ? (
				<p>Advance the simulation to view charts.</p>
			) : (
				<>
					<h3>Signal timeline</h3>
					<div className="strip">
						{runs.map((r) => (
							<span
								key={`${r.start}-${r.stage}`}
								style={{
									flexGrow: r.end - r.start,
									background: r.stage.endsWith("yellow")
										? "#ffca62"
										: r.stage === "all_red"
											? "#fe7171"
											: colors[sides.findIndex((s) => r.stage.startsWith(s))],
								}}
								title={`${pretty(r.stage)} · ${r.start}–${r.end} s`}
							>
								{r.stage.endsWith("green") ? r.stage[0].toUpperCase() : ""}
							</span>
						))}
					</div>
					<p>
						N / E / S / W indicate green. Gold marks yellow transitions and red
						marks clearance. Hover for times.
					</p>
					{charts.map((chart) => (
						<Plot chart={chart} points={visible} key={chart.title} />
					))}
				</>
			)}
		</>
	);
});
