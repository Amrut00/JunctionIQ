import { useState } from "react";
import result from "../../docs/final_summary.json";
import { readable } from "./research.ts";

const labels = [
	"Delay / due (s)",
	"Throughput (veh/h)",
	"Mean wait (s)",
	"Median wait (s)",
	"P95 wait (s)",
	"Max wait (s)",
	"Longest continuous stop (s)",
	"Peak simultaneous queue",
	"Largest approach peak",
	"Pending",
	"Unfinished",
	"Pending vehicle-seconds",
	"Wait >120 s",
	"Wait >180 s",
	"Wait >300 s",
	"Missed greens",
	"Worst direction (s)",
	"Green utilization (%)",
	"Transition time (s)",
	"Fairness overrides",
	"Safety overrides",
	"Red beyond target",
	"Crossed",
	"Due",
	"Inserted",
];
const bins = ["≤30", "30–60", "60–120", "120–180", "180–300", ">300"];
const profiles = Object.keys(result.groups);
const primary = profiles.slice(1, 11) as (keyof typeof result.groups)[];
const interval = ([v, lo, hi]: number[]) =>
	`${v.toFixed(2)} [${lo.toFixed(2)}, ${hi.toFixed(2)}]`;

export function FinalEvaluation() {
	const [profile, setProfile] = useState<keyof typeof result.groups>("primary");
	const [side, setSide] = useState(0);
	const [metric, pick] = useState(4);
	const arms = result.groups[profile];
	const values = arms.map((a) => a.rows[side][metric]);
	const max = Math.max(0.001, ...values.map((v) => v ?? 0));
	const changes = primary.map((p) => {
		const g = result.groups[p];
		const d = (i: number) => g[i].rows[0][0] as number;
		return [d(0) - d(5), d(4) - d(5)];
	});
	const extent = Math.max(...changes.flat().map(Math.abs));
	const totals = Object.values(result.groups)
		.slice(1)
		.flatMap((g) => g.flatMap((a) => a.flags))
		.reduce((a, b) => a + b, 0);
	return (
		<details open className="validation finalStudy">
			<summary>Phase 5 · Final independent evaluation</summary>
			<p>
				1,560 runs · 20 unseen seeds · 900 s · AI V3.1-B independent B-123 ·{" "}
				Audit flags · {totals} (V1 clearance, Heavy seed 513709). Zero
				collisions and accounting errors.
			</p>
			<h3>Primary delay savings · AI versus reference</h3>
			<small>
				Ten equally weighted profiles. Paired 95% intervals from 10,000 seed
				bootstrap samples. Positive favors AI.
			</small>
			<table>
				<thead>
					<tr>
						<th>Reference</th>
						<th>Seconds [95% CI]</th>
						<th>Percent [95% CI]</th>
						<th>Case W/T/L</th>
					</tr>
				</thead>
				<tbody>
					{Object.entries(result.comparisons).map(([k, c]) => (
						<tr key={k}>
							<td>{result.names[result.arms.indexOf(k)]}</td>
							<td>{interval(c.seconds)}</td>
							<td>{interval(c.percent)}</td>
							<td>{c.cases.join(" / ")}</td>
						</tr>
					))}
				</tbody>
			</table>
			<div className="line setup">
				<label>
					Panel{" "}
					<select
						aria-label="Panel"
						value={profile}
						onChange={(e) =>
							setProfile(e.target.value as keyof typeof result.groups)
						}
					>
						{profiles.map((p, i) => (
							<option key={p} value={p}>
								{i === 0
									? "Primary mean"
									: (i > 10 ? "Diagnostic · " : "") + readable(p)}
							</option>
						))}
					</select>
				</label>
				<label>
					Approach{" "}
					<select
						aria-label="Approach"
						value={side}
						onChange={(e) => setSide(Number(e.target.value))}
					>
						{result.sides.map((s, i) => (
							<option key={s} value={i}>
								{readable(s)}
							</option>
						))}
					</select>
				</label>
				<label>
					Compare{" "}
					<select
						aria-label="Compare"
						value={metric}
						onChange={(e) => pick(Number(e.target.value))}
					>
						{labels.map((m, i) => (
							<option key={m} value={i}>
								{m}
							</option>
						))}
					</select>
				</label>
			</div>
			<table>
				<thead>
					<tr>
						<th>Controller</th>
						<th>{labels[metric]}</th>
						<th>Delay (s)</th>
						<th>veh/h</th>
						<th>Peak queue</th>
						<th>Fairness overrides</th>
					</tr>
				</thead>
				<tbody>
					{arms.map((arm, i) => (
						<tr key={result.arms[i]}>
							<td>{result.names[i]}</td>
							<td>
								<div
									className="finalBar"
									style={{
										backgroundSize: `${(100 * (values[i] ?? 0)) / max}% 100%`,
									}}
								>
									{values[i]?.toFixed(3) ?? "—"}
								</div>
							</td>
							{[0, 1, 7, 19].map((j) => (
								<td key={j}>{arm.rows[side][j]?.toFixed(2) ?? "—"}</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
			<small>
				Episode means · cumulative stopped waits unless marked continuous · —
				unavailable or inapplicable. Native has no supervisor.
			</small>
			<details>
				<summary>Scenario savings · primary profiles</summary>
				<table>
					<thead>
						<tr>
							<th>Seconds saved by AI</th>
							<th>vs V1</th>
							<th>vs V5</th>
						</tr>
					</thead>
					<tbody>
						{primary.map((p, i) => (
							<tr key={p}>
								<td>{readable(p)}</td>
								{changes[i].map((v, j) => (
									<td key={result.arms[j ? 4 : 0]}>
										<div
											className={v < 0 ? "finalBar regression" : "finalBar"}
											style={{
												backgroundSize: `${(100 * Math.abs(v)) / extent}% 100%`,
											}}
										>
											{v > 0 ? "+" : ""}
											{v.toFixed(2)}
										</div>
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</details>
			<details>
				<summary>
					Cumulative waiting distribution · {readable(profile)} · all approaches
				</summary>
				<small>
					Share of inserted vehicles by seconds stopped. Upper boundaries
					included.
				</small>
				<table>
					<thead>
						<tr>
							<th>Controller</th>
							{bins.map((b) => (
								<th key={b}>{b}</th>
							))}
						</tr>
					</thead>
					<tbody>
						{arms.map((a, i) => (
							<tr key={result.arms[i]}>
								<td>{result.names[i]}</td>
								{a.bins.map((n, j) => {
									const percent = (100 * n) / a.bins.reduce((s, v) => s + v, 0);
									return (
										<td key={bins[j]}>
											<div
												className="finalBar"
												title={`${n} vehicles`}
												style={{ backgroundSize: `${percent}% 100%` }}
											>
												{percent.toFixed(2)}%
											</div>
										</td>
									);
								})}
							</tr>
						))}
					</tbody>
				</table>
			</details>
		</details>
	);
}
