import { fmt, duration } from "./insights/format.ts";
import { metrics } from "./protocol.ts";
import { sides, type Analytics, type Side, type Frame } from "./types.ts";
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
export function Sidebar({
	f,
	stats,
	inspect,
	warnings,
}: {
	inspect: (s: Side) => void;
	warnings: () => void;
	f?: Frame;
	stats?: Analytics;
}) {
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
						{f?.timing ? `${used} s elapsed` : f ? `${used} / ${total} s` : "—"}
					</span>
				</div>
				{f?.timing ? (
					<div className="timing">
						{f.timing.stage === "waiting" ? (
							"Waiting for junction clearance"
						) : color === "green" ? (
							<>
								<div>
									{used < f.timing.minimum ? "Minimum lock" : "Minimum met"} ·{" "}
									{f.timing.minimum} s min · {f.timing.maximum} s competing cap
								</div>
								<div>
									{f.timing.reserved
										? `Changing to ${f.timing.reserved}`
										: !f.timing.competing
											? "Resting · no competition"
											: used >= f.timing.minimum
												? "Extending"
												: "Serving"}{" "}
									{f.timing.evaluation != null
										? `· Review at ${f.timing.evaluation} s`
										: "· Final interval"}
								</div>
							</>
						) : (
							<>
								Mandatory {f.timing.mandatory} s left ·{" "}
								{f.timing.reserved
									? `Pending ${f.timing.reserved}`
									: "Release checked"}
							</>
						)}
					</div>
				) : (
					<>
						<div className="flex items-center gap-3">
							<div className="track grow">
								<div className={color} style={{ width: `${percent}%` }} />
							</div>
							<span>{percent}%</span>
						</div>
						<small>
							{f ? `${f.remaining_s} s remaining` : "Waiting for signal"}
						</small>
					</>
				)}
			</section>
			<section className="metrics">
				<h2>
					Live metrics{" "}
					<small
						className="float-right text-xs font-normal text-slate-400"
						title="Analytics time"
					>
						{stats?.time_s != null ? duration(stats.time_s) : ""}
					</small>
				</h2>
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
					<button
						type="button"
						key={side}
						className="row"
						onClick={() => inspect(side)}
					>
						<span>{cap(side)}</span>
						<b>{m?.queues[i] ?? "—"}</b>
						<div className="track">
							<div
								className="yellow"
								style={{ width: `${m ? (100 * m.queues[i]) / m.max : 0}%` }}
							/>
						</div>
					</button>
				))}
				<button
					type="button"
					className="pulse"
					onClick={warnings}
					title={`Longest now: ${stats?.longest?.id ?? "none"} · Cumulative record: ${stats?.record_id ?? "none"} · Open warnings`}
				>
					<span>
						Peak {stats?.peak ?? "—"} · Pending {stats?.pending ?? "—"}
					</span>
					<strong>{stats?.warnings ?? 0} warnings</strong>
					<span>
						Longest {stats?.longest?.id ?? "—"} ·{" "}
						{fmt(stats?.longest?.seconds ?? 0, " s")}
					</span>
					<span title={`${stats?.maximum ?? 0} seconds`}>
						Record {fmt(stats?.maximum ?? 0, " s")}
					</span>
				</button>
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
