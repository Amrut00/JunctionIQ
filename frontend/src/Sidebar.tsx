import { metrics } from "./protocol.ts";
import { sides, type Analytics, type Frame } from "./types.ts";
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
export function Sidebar({ f, stats }: { f?: Frame; stats?: Analytics }) {
	const stage = f?.signal.stage || "";
	const color = stage.split("_").at(-1);
	const used = f?.signal.elapsed_s ?? 0,
		total = used + (f?.remaining_s ?? 0);
	const percent = total ? Math.round((100 * used) / total) : 0;
	const m = stats && metrics(stats);
	return (
		<aside>
			<section className="phase">
				<h2>Signal phase</h2>
				<div className="flex items-center gap-3">
					<i className={color} />
					<strong>{stage ? cap(stage.replace("_", " ")) : "—"}</strong>
					<span className="ml-auto" title="Elapsed / total">
						{f ? `${used} / ${total} s` : "—"}
					</span>
				</div>
				<div className="flex items-center gap-3">
					<div className="track grow">
						<div className={color} style={{ width: `${percent}%` }} />
					</div>
					<span>{percent}%</span>
				</div>
				<small>
					{f ? `${f.remaining_s} s remaining` : "Waiting for signal"}
				</small>
			</section>
			<section className="metrics">
				<h2>Live metrics</h2>
				<div className="grid grid-cols-2 grow">
					{[
						[m?.active, "Active vehicles"],
						[m?.queue, "Queued"],
						[
							m?.current_wait_s == null
								? "—"
								: `${m.current_wait_s.toFixed(1)} s`,
							"Mean wait",
						],
						[m?.crossed, "Crossed"],
					].map(([value, title]) => (
						<div key={title}>
							<strong>{value ?? "—"}</strong>
							<span>{title}</span>
						</div>
					))}
				</div>
			</section>
			<section className="queues">
				<h2>Queue by approach</h2>
				{sides.map((side, i) => (
					<div key={side} className="row">
						<span>{cap(side)}</span>
						<b>{m?.queues[i] ?? "—"}</b>
						<div className="track">
							<div
								className="yellow"
								style={{ width: `${m ? (100 * m.queues[i]) / m.max : 0}%` }}
							/>
						</div>
					</div>
				))}
				<details>
					<summary>Metric definitions</summary>
					<p>
						Active includes all vehicles in the network. Mean wait is their
						current continuous wait. Queues count incoming vehicles below 0.1
						m/s across full lanes. Bars scale to the longest queue. Crossings
						are cumulative.
					</p>
				</details>
			</section>
		</aside>
	);
}
