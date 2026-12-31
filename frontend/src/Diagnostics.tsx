import { useState, useEffect } from "react";
import { X, Workflow } from "lucide-react";
import { api, type Session } from "./useSession.ts";
import { sides, type Frame, type Decision } from "./types.ts";
import { Badges } from "./Badges.tsx";
import { number, readable, download } from "./research.ts";

function Scores({ decision }: { decision: Decision }) {
	const p = decision.policy;
	if (!p?.logits) return null;
	return (
		<div>
			<small>
				Masked logits · uncalibrated · {p.latency_us?.toFixed(1)} µs
			</small>
			<p>
				{["HOLD", "SWITCH", ...sides]
					.map(
						(label, i) =>
							`${label} ${p.logits?.[i]?.toFixed(2) ?? "unavailable"}`,
					)
					.join(" · ")}
			</p>
		</div>
	);
}

function EventRow({ d }: { d: Decision }) {
	const p = d.policy;
	return (
		<article>
			<b>
				{d.time_s} s · {d.approach ? readable(d.approach) : ""}{" "}
				{readable(d.phase)} {d.elapsed_s != null ? `(${d.elapsed_s} s)` : ""} →{" "}
				{readable(d.stage)}
			</b>
			<p>
				{p?.explanation} {d.explanation}
			</p>
			{d.approach && (
				<small>
					Proposed {readable(d.requested)}{" "}
					{d.accepted == null
						? ""
						: d.accepted
							? "· accepted"
							: "· not accepted"}{" "}
					· Applied {readable(d.applied)}{" "}
					{d.override && <em>{readable(d.override)} override</em>}{" "}
					{d.fallback && <em>{readable(d.fallback)}</em>}
				</small>
			)}
			{p?.logits && <Scores decision={d} />}
			{p?.scores && (
				<details>
					<summary>Priority at {d.time_s} s</summary>
					{sides
						.map((k) => `${readable(k)} ${number(p.scores?.[k].score)}`)
						.join(" · ")}{" "}
					· Threshold {number(p.penalty)}
				</details>
			)}
		</article>
	);
}
type Page = { generation: number; rows: Decision[]; more: boolean };
function History({
	g,
	controller,
	name,
	badges,
}: {
	g: number;
	controller: string;
	name?: string;
	badges?: string[];
}) {
	const [kind, setKind] = useState("all"),
		[before, setBefore] = useState(0),
		[page, setPage] = useState<Page>(),
		[error, fail] = useState(""),
		[refresh, reload] = useState(0);
	const base = `${api}/analytics/decisions?generation=${g}&kind=${kind}`;
	useEffect(() => {
		const a = new AbortController();
		const load = () =>
			fetch(`${base}&before=${before}&_=${refresh}`, { signal: a.signal })
				.then(async (r) => {
					if (!r.ok) throw Error();
					const data: Page = await r.json();
					if (!a.signal.aborted && data.generation === g) {
						setPage(data);
						fail("");
					}
				})
				.catch(() => {
					if (!a.signal.aborted)
						fail("History unavailable. Refresh this episode.");
				});
		load();
		return () => a.abort();
	}, [base, g, before, refresh]);
	async function save() {
		try {
			const rows: Decision[] = [];
			let cursor = 0;
			for (let i = 0; i < 41; i++) {
				const response = await fetch(`${base}&limit=100&before=${cursor}`);
				if (!response.ok) throw Error();
				const p: Page = await response.json();
				if (p.generation !== g) throw Error();
				rows.push(...p.rows);
				if (!p.more) break;
				cursor = p.rows.at(-1)?.id ?? 0;
			}
			download(
				{
					generation: g,
					controller,
					controller_name: name,
					badges,
					kind,
					rows,
				},
				"decisions",
			);
		} catch {
			fail("Could not export this generation.");
		}
	}
	return (
		<>
			<div className="line">
				<select
					aria-label="Decision filter"
					value={kind}
					onChange={(e) => {
						setKind(e.target.value);
						setBefore(0);
						setPage(undefined);
					}}
				>
					{Object.entries(
						controller === "native"
							? { all: "Schedule", changes: "Phase changes" }
							: {
									all: "All decisions",
									extensions: "Green extensions",
									changes: "Phase changes",
									fairness: "Fairness overrides",
									safety: "Safety overrides",
									sensor: "Sensor failures",
								},
					).map(([v, n]) => (
						<option key={v} value={v}>
							{n}
						</option>
					))}
				</select>
				<button
					type="button"
					onClick={() => {
						setBefore(0);
						reload((x) => x + 1);
					}}
				>
					Latest
				</button>
				<button type="button" onClick={save}>
					Export JSON
				</button>
			</div>
			{error}
			{page?.rows.map((d) => (
				<EventRow d={d} key={d.id} />
			))}
			{page?.rows.length === 0 && <p>No matching decisions yet.</p>}
			{page?.more && (
				<button
					type="button"
					onClick={() => setBefore(page.rows.at(-1)?.id ?? 0)}
				>
					Older decisions
				</button>
			)}
		</>
	);
}
export function Diagnostics({ s, f }: { s: Session; f: Frame }) {
	const [tab, open] = useState("");
	const d = s.stats?.decisions,
		entry = s.options?.controllers.find((c) => c.id === f.controller),
		last = d?.policy,
		p = last?.policy;
	return (
		<>
			<button
				type="button"
				className="decisionOpen"
				aria-expanded={!!tab}
				onClick={() => open(tab ? "" : "Decision")}
			>
				<Workflow />
				Controller decisions
			</button>
			{tab && (
				<section className="diagnostics lab" aria-label="Controller decisions">
					<div className="line">
						<h2>{entry?.name}</h2>
						<Badges labels={entry?.badges} />
						<button
							className="ml-auto"
							type="button"
							aria-label="Close decisions"
							onClick={() => open("")}
						>
							<X />
						</button>
					</div>
					<div className="line">
						{["Decision", ...(f.timing ? ["Supervision"] : []), "History"].map(
							(k) => (
								<button
									type="button"
									key={k}
									aria-pressed={tab === k}
									onClick={() => open(k)}
								>
									{k}
								</button>
							),
						)}
					</div>
					{tab === "History" ? (
						<History
							g={f.generation}
							controller={f.controller}
							name={entry?.name}
							badges={entry?.badges}
						/>
					) : tab === "Supervision" && d?.services ? (
						<>
							<p>
								{f.timing?.stage === "waiting"
									? "Waiting for junction clearance"
									: readable(f.signal.stage) +
										" · mandatory " +
										f.timing?.mandatory +
										" s"}{" "}
								· Safety overrides {d.counts.safety ?? 0} · Fallbacks{" "}
								{d.counts.fallbacks ?? 0} · {d.fault || "No fault"}
							</p>
							<table>
								<thead>
									<tr>
										{[
											"Side",
											"Call",
											"Red",
											"Since service",
											"Left",
											"Risk",
											"Overrides",
										].map((k) => (
											<th key={k}>{k}</th>
										))}
									</tr>
								</thead>
								<tbody>
									{sides.map((k) => {
										const h = d.services?.[k];
										if (!h) return null;
										const risk = h.remaining_s != null && h.remaining_s <= 28;
										return (
											<tr key={k}>
												<td>
													{readable(k)}
													<br />
													{f.signal.colors[k]}
												</td>
												<td>{h.present ? "Yes" : "No"}</td>
												<td>{h.demand_red_s}</td>
												<td>{h.since_service_s}</td>
												<td>{number(h.remaining_s)}</td>
												<td className={risk ? "yellow" : ""}>
													{risk ? "Tight" : "—"}
												</td>
												<td>{h.overrides}</td>
											</tr>
										);
									})}
								</tbody>
							</table>
							<small>
								100 m detector · seconds · Tight at 28 s or less. The {d.target}{" "}
								s target covers observed approach service. Individual vehicles
								can miss multiple greens.
							</small>
						</>
					) : entry?.id === "expert_guided" && f.timing && d ? (
						<>
							<h3>Independent · B-123 · CPU · every eligible second</h3>
							<p>
								{readable(f.timing.stage)} ·{" "}
								{f.timing.mandatory > 0
									? `${f.timing.mandatory} s mandatory remaining`
									: "Minimum met"}{" "}
								·{" "}
								{f.timing.reserved
									? `Reserved ${f.timing.reserved}`
									: `Competing cap ${f.timing.maximum} s`}{" "}
								· No scheduled wait
							</p>
							{f.timing.fault && <em>{f.timing.fault}</em>}
							<p>
								Neural decisions {p?.neural_count ?? 0} · Voluntary switches{" "}
								{p?.voluntary ?? 0} · Overrides{" "}
								{(d.counts.safety ?? 0) + (d.counts.fairness ?? 0)}
							</p>
							{last && p?.legal && (
								<p>
									Mask at {last.time_s} s ·{" "}
									{["HOLD", ...sides]
										.map(
											(a, i) =>
												`${a} ${p.legal?.[i] ? "legal" : "unavailable"}`,
										)
										.join(" · ")}
								</p>
							)}
							{d.latest && <EventRow d={d.latest} />}
							{!d.neural ? (
								<p>Waiting for a neural choice.</p>
							) : (
								d.latest?.id !== d.neural.id && (
									<>
										<h3>Last neural choice</h3>
										<EventRow d={d.neural} />
									</>
								)
							)}
						</>
					) : (
						<>
							{d?.meaningful ? (
								<EventRow d={d.meaningful} />
							) : (
								<p>Waiting for the first evaluation.</p>
							)}
							{!f.timing ? (
								<p>
									Scheduled green, yellow and all-red repeat in clockwise order.
									No demand-based decisions.
								</p>
							) : (
								<>
									{d?.latest &&
										d.latest.id !== d.meaningful?.id &&
										d.latest.id !== last?.id && <EventRow d={d.latest} />}
									{last && last.id !== d?.meaningful?.id && (
										<EventRow d={last} />
									)}
									<small>
										Minimum {f.timing.minimum} s · competing cap{" "}
										{f.timing.maximum} s · yellow 3 s · clearance ≥6 s
									</small>
									{last && p && !p.model && (
										<>
											<h3>Detector zone · 100 m · {last.time_s} s</h3>
											{p.mode && (
												<p>
													Demand · {readable(p.mode)}{" "}
													{p.budget_s != null && (
														<>
															{" "}
															· Service budget {p.budget_s} s{" "}
															{p.lane_recovery && " · Lane recovery"}
														</>
													)}
												</p>
											)}
											{p.scores ? (
												<>
													<table>
														<thead>
															<tr>
																{[
																	"Approach",
																	"Priority",
																	"Queue",
																	"Discharge/s",
																	"Left (s)",
																].map((k) => (
																	<th key={k}>{k}</th>
																))}
															</tr>
														</thead>
														<tbody>
															{sides.map((k) => {
																const v = p.scores?.[k];
																if (!v) return null;
																return (
																	<tr key={k}>
																		<td
																			className={
																				f.signal.colors[k] === "green"
																					? "green"
																					: last.requested ===
																							`REQUEST_${k.toUpperCase()}`
																						? "yellow"
																						: ""
																			}
																		>
																			{readable(k)}{" "}
																			{f.signal.colors[k] === "green"
																				? "· served"
																				: last.requested ===
																						`REQUEST_${k.toUpperCase()}`
																					? "· proposed"
																					: ""}
																		</td>
																		<td>
																			{number(v.score)}
																			<div className="meter">
																				<div
																					style={{ width: `${v.score * 100}%` }}
																				/>
																			</div>
																		</td>
																		<td>
																			{v.queue}
																			{v.saturated ? " *" : ""}
																		</td>
																		<td>{number(v.discharge_vps)}</td>
																		<td>{number(v.remaining_s)}</td>
																	</tr>
																);
															})}
														</tbody>
													</table>
													<details>
														<summary>
															Calculation ·{" "}
															{p.budget_s != null
																? `service budget ${p.budget_s} s`
																: `switch threshold ${number(p.penalty)}`}
														</summary>
														{sides.map((k) => {
															const v = p.scores?.[k];
															return (
																v && (
																	<p key={k}>
																		<b>{readable(k)}</b> ·{" "}
																		{(
																			[
																				"pressure",
																				"urgency",
																				"forecast",
																			] as const
																		)
																			.map(
																				(j) =>
																					j +
																					" " +
																					number(v[j]) +
																					" × " +
																					entry?.config[j],
																			)
																			.join(" + ")}{" "}
																		· {readable(v.state)} · productive{" "}
																		{v.productive_s} s · saturated{" "}
																		{v.saturated_s} s{" "}
																		{v.lane_discharge && (
																			<>
																				<br />
																				Lanes 0 / 1 / 2 · crossings in 10 s{" "}
																				{v.lane_discharge.join(" / ")} ·
																				residual streak{" "}
																				{v.residual?.join(" / ")}
																			</>
																		)}
																	</p>
																)
															);
														})}
													</details>
													<small>
														* Saturated detector. Priority is a weighted score.
														Minimum green, switching cost, deadlines and
														clearance can defer the top approach.
													</small>
												</>
											) : (
												<p>
													Near stop line {p.near} · Last passage{" "}
													{number(p.passage_s)} s · Gap {p.gap_s} /{" "}
													{p.passage_gap_s} s<br />
													Competing {p.competing.join(", ") || "none"} · Next
													call {readable(p.next_call)}
												</p>
											)}
										</>
									)}
								</>
							)}
						</>
					)}
				</section>
			)}
		</>
	);
}
