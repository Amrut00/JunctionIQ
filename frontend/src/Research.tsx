import { useEffect, useRef, useState } from "react";
import {
	Maximize,
	Minimize,
	Pause,
	Play,
	StepForward,
	RotateCcw,
	Scan,
} from "lucide-react";
import { FinalEvaluation } from "./FinalEvaluation.tsx";
import { Badges } from "./Badges.tsx";
import { api, type Session } from "./useSession.ts";
import { sides, type Frame, type Geometry, type Options } from "./types.ts";
import { Scene } from "./render/scene.ts";
import {
	controllerInfo,
	number,
	signed,
	measures,
	delta,
	download,
	readable,
	synchronized,
	type Row,
} from "./research.ts";

type Settings = {
	scenario: string;
	duration: number;
	seed: number;
	a: string;
	b: string;
};
type Arm = Frame & {
	metrics: Record<string, Row>;
	decision: {
		time_s: number | null;
		applied: string | null;
		text: string;
		execution: string;
	};
};
type Packet = {
	seq: number;
	time_s: number;
	arms: Arm[];
	geometry?: Geometry;
	hash: string;
	finished: boolean;
};
function controllerLabel(options: Options, id: string) {
	const { name, badges } = controllerInfo(options, id);
	return (
		<span title={options.controllers.find((c) => c.id === id)?.description}>
			{name} <Badges labels={badges} />
		</span>
	);
}
function Choice({
	disabled,
	title,
	value,
	select,
	items,
}: {
	title: string;
	value: string;
	select: (value: string) => void;
	items: Record<string, string>;
	disabled?: string;
}) {
	return (
		<label>
			{title}
			<select
				aria-label={title}
				value={value}
				onChange={(e) => select(e.target.value)}
			>
				{Object.entries(items).map(([id, label]) => (
					<option key={id} value={id} disabled={id === disabled}>
						{label}
					</option>
				))}
			</select>
		</label>
	);
}
const choices = (ids: readonly string[]) =>
	Object.fromEntries(ids.map((v) => [v, readable(v)]));
const controllers = (options: Options) =>
	Object.fromEntries(
		options.controllers.map((c) => [
			c.id,
			c.unavailable ? `${c.name} · ${c.unavailable}` : c.name,
		]),
	);
const directions = choices(["total", ...sides]);
function Canvas({ scene }: { scene: Scene }) {
	const ref = useRef<HTMLDivElement>(null);
	const [error, fail] = useState("");
	useEffect(() => {
		let gone = false,
			stop: (() => void) | undefined;
		if (ref.current)
			scene
				.mount(ref.current)
				.then((clean) => {
					if (gone) clean();
					else stop = clean;
				})
				.catch((e) => fail(String(e)));
		return () => {
			gone = true;
			stop?.();
		};
	}, [scene]);
	return (
		<div className="map relative">
			<div className="absolute inset-0" ref={ref} />
			{error}
		</div>
	);
}
function Difference({
	k,
	a,
	b,
}: {
	k: string;
	a: number | null;
	b: number | null;
}) {
	const d = delta(k, a, b);
	return (
		<>
			<td>{number(a)}</td>
			<td>{number(b)}</td>
			<td className={d.better == null ? "" : d.better ? "green" : "loss"}>
				{signed(d.change)}
			</td>
			<td>{d.pct == null ? "—" : `${signed(d.pct)}%`}</td>
		</>
	);
}
function Chart({ samples }: { samples: number[][] }) {
	const [metric, select] = useState("Queue");
	const offset = metric === "Queue" ? 0 : 2;
	const peak = Math.max(
		0,
		...samples.flatMap((pair) => pair.slice(offset, offset + 2)),
	);
	const max = Math.max(1, peak);
	return (
		<div className="spark">
			<div className="line">
				<Choice
					title="Junction"
					value={metric}
					items={{ Queue: "Queue", Crossed: "Crossed" }}
					select={select}
				/>
				<small>
					Last {samples.length / 2} s · peak {peak}
				</small>
			</div>
			<svg
				role="img"
				aria-label={`${metric} history for both controllers`}
				viewBox="0 0 300 64"
				preserveAspectRatio="none"
			>
				{[0, 1].map((i) => (
					<polyline
						key={i}
						points={samples
							.map(
								(pair, j) =>
									(300 * j) / Math.max(1, samples.length - 1) +
									"," +
									(62 - (60 * pair[i + offset]) / max),
							)
							.join(" ")}
						fill="none"
						stroke={i ? "#ffc65a" : "#37f3a5"}
						strokeWidth="2"
						vectorEffect="non-scaling-stroke"
					/>
				))}
			</svg>
		</div>
	);
}
function Analytics({
	options,
	data,
	config,
	samples,
}: {
	options: Options;
	data: Packet;
	config: Settings;
	samples: number[][];
}) {
	const [side, setSide] = useState("total");
	const [a, b] = data.arms.map((r) => r.metrics[side]);
	const diff = Object.keys(measures).map((k) => ({
		k,
		...delta(k, a[k], b[k]),
	}));
	function save(format: "json" | "csv") {
		const metrics = Object.fromEntries(
			Object.keys(data.arms[0].metrics).map((key) => [
				key,
				Object.fromEntries(
					Object.keys(measures).map((k) => {
						const [a, b] = data.arms.map((r) => r.metrics[key][k]);
						return [k, { a: a ?? null, b: b ?? null, ...delta(k, a, b) }];
					}),
				),
			]),
		);
		download(
			{
				config,
				controllers: {
					a: controllerInfo(options, config.a),
					b: controllerInfo(options, config.b),
				},
				time_s: data.time_s,
				demand_sha256: data.hash,
				decisions: data.arms.map((a) => a.decision),
				metrics,
			},
			"comparison",
			format,
		);
	}
	return (
		<section className="compstats">
			<div className="line">
				<h2>{data.finished ? "Episode summary" : "Comparative analytics"}</h2>
				<Choice
					title="Direction"
					value={side}
					items={directions}
					select={setSide}
				/>
				<button type="button" onClick={() => save("json")}>
					JSON
				</button>
				<button type="button" onClick={() => save("csv")}>
					CSV
				</button>
			</div>
			<div className="charts">
				<Chart samples={samples} />
				<div>
					<b>B relative to A</b>
					<p>
						{diff.filter((v) => v.better).length} improved ·{" "}
						{diff.filter((v) => v.better === false).length} regressed
					</p>
					<small>
						Arrows show preferred direction. Intervention counts describe
						supervision. Dashes mark missing measurements or undefined
						percentages.
					</small>
				</div>
			</div>
			<table>
				<thead>
					<tr>
						<th>Measure</th>
						<th className="green">
							A · {controllerInfo(options, config.a).name}
						</th>
						<th className="yellow">
							B · {controllerInfo(options, config.b).name}
						</th>
						<th>B − A</th>
						<th>Change</th>
					</tr>
				</thead>
				<tbody>
					{diff.map(({ k, up }) => (
						<tr key={k}>
							<td>
								{measures[k]} {up ? "↑" : "↓"}
							</td>
							<Difference k={k} a={a[k]} b={b[k]} />
						</tr>
					))}
				</tbody>
			</table>
		</section>
	);
}
function Compare({ options }: { options: Options }) {
	const [config, set] = useState<Settings>({
		scenario: "balanced",
		seed: 42,
		duration: 900,
		a: "native",
		b: "adaptive",
	});
	const [data, update] = useState<Packet>(),
		[error, fail] = useState(""),
		[running, play] = useState(false),
		[speed, rate] = useState(5),
		[large, maximize] = useState(-1),
		[stats, show] = useState(false);
	const [linked, link] = useState(false);
	const [scenes] = useState(() => [new Scene(), new Scene()]);
	useEffect(() => {
		const [a, b] = scenes.map((s) => s.camera);
		if (linked && large === -1) {
			a.peer = b;
			b.peer = a;
			a.sync();
		}
		return () => {
			a.peer = undefined;
			b.peer = undefined;
		};
	}, [linked, large, scenes]);
	const samples = useRef<number[][]>([]);
	const step = useRef<() => void>(() => {});
	const clock = useRef({ speed, running });
	useEffect(() => {
		clock.current = { speed, running };
		if (running) step.current();
	}, [running, speed]);
	useEffect(() => {
		update(undefined);
		fail("");
		play(false);
		clock.current.running = false;
		samples.current = [];
		for (const scene of scenes) scene.reset();
		if (config.a === config.b) {
			fail("Select two different controllers.");
			return;
		}
		// Coalesce configuration changes and allow the previous pair to finish closing.
		let attempts = 0;
		let retry = 0;
		let stop = () => {};
		let cancelled = false;
		function connect() {
			const ws = new WebSocket(`${api.replace(/^http/, "ws")}/compare`);
			let gone = false,
				done = false,
				busy = true,
				seq = 0,
				timer = 0,
				start = 0;
			ws.onopen = () => {
				if (!gone) ws.send(JSON.stringify(config));
			};
			step.current = () => {
				if (!busy && !gone && !done && ws.readyState === 1) {
					clearTimeout(timer);
					busy = true;
					start = performance.now();
					ws.send("step");
				}
			};
			ws.onmessage = (e) => {
				if (gone) return;
				const p: Packet = JSON.parse(e.data);
				if (
					!synchronized(
						p.seq,
						p.arms.map((a) => a.time_s),
						seq++,
					) ||
					p.time_s !== p.seq * 0.5
				) {
					fail("Comparison clocks diverged");
					ws.close();
					return;
				}
				const now = performance.now();
				for (const [i, arm] of p.arms.entries()) {
					if (p.geometry)
						scenes[i].reset({
							geometry: p.geometry,
							signals: p.geometry.stop_segments,
							config: { ...config, name: config.scenario, network: "extended" },
						});
					scenes[i].timeline.push(
						{
							...arm,
							state:
								clock.current.running && !p.finished ? "running" : "paused",
							speed: clock.current.speed,
							generation: 1,
							frame: p.seq,
						},
						now,
					);
				}
				if (p.seq)
					samples.current.push(
						["queue", "crossed"].flatMap((k) =>
							p.arms.map((a) => a.metrics.total[k] ?? 0),
						),
					);
				if (samples.current.length > 240) samples.current.shift();
				update(p);
				busy = false;
				done = p.finished;
				if (done) {
					play(false);
					show(true);
				} else if (clock.current.running)
					timer = window.setTimeout(
						() => {
							if (clock.current.running && !gone) step.current();
						},
						Math.max(0, 500 / clock.current.speed - (now - start)),
					);
			};
			ws.onclose = (e) => {
				if (!gone && !done) {
					if (seq === 0 && e.code === 1006 && attempts < 4 && !cancelled) {
						retry = window.setTimeout(connect, 350 * 2 ** attempts++);
						return;
					}
					play(false);
					fail(
						e.reason || "Connection closed. Reset to start a new matched pair.",
					);
				}
			};
			stop = () => {
				gone = true;
				clearTimeout(timer);
				ws.close();
				step.current = () => {};
			};
		}
		retry = window.setTimeout(connect, 250);
		return () => {
			cancelled = true;
			clearTimeout(retry);
			stop();
		};
	}, [config, scenes]);
	return (
		<div className="lab research">
			<form
				className="line setup"
				onSubmit={(e) => {
					e.preventDefault();
					const fields = new FormData(e.currentTarget);
					const seed = Number(fields.get("seed"));
					const duration = Number(fields.get("duration"));
					if (seed !== config.seed || duration !== config.duration) {
						set({ ...config, seed, duration });
					}
				}}
			>
				<Choice
					title="A"
					items={controllers(options)}
					disabled={options.controllers.find((c) => c.unavailable)?.id}
					value={config.a}
					select={(a) => set({ ...config, a })}
				/>
				<Choice
					title="B"
					items={controllers(options)}
					disabled={options.controllers.find((c) => c.unavailable)?.id}
					value={config.b}
					select={(b) => set({ ...config, b })}
				/>
				<Choice
					title="Scenario"
					items={choices(options.scenarios)}
					value={config.scenario}
					select={(scenario) => set({ ...config, scenario })}
				/>
				<label>
					Seed
					<input
						type="number"
						name="seed"
						min="0"
						max="2147483647"
						required
						defaultValue={42}
					/>
				</label>
				<label>
					Seconds
					<input
						type="number"
						name="duration"
						min=".5"
						step=".5"
						max="3600"
						required
						defaultValue={900}
					/>
				</label>
				<button type="submit">Apply</button>
			</form>
			<div className="line transport">
				<button
					type="button"
					className="accent"
					disabled={!data || data.finished || !!error}
					onClick={() => play(!running)}
				>
					{running ? <Pause /> : <Play />}
					{running ? "Pause" : "Play"}
				</button>
				<button
					type="button"
					title="Step both"
					disabled={!data || running || data.finished || !!error}
					onClick={() => step.current()}
				>
					<StepForward />
				</button>
				<button
					type="button"
					title="Reset pair"
					onClick={() => set({ ...config })}
				>
					<RotateCcw />
				</button>
				<button
					type="button"
					title="Fit both"
					onClick={() => {
						for (const s of scenes) s.camera.action("fit");
					}}
				>
					<Scan />
				</button>
				<button
					type="button"
					aria-pressed={linked}
					disabled={large !== -1}
					onClick={() => link(!linked)}
				>
					Link cameras
				</button>
				<Choice
					title="Speed"
					items={Object.fromEntries(options.speeds.map((v) => [v, `${v}×`]))}
					value={String(speed)}
					select={(v) => rate(Number(v))}
				/>
				<b>
					{data?.time_s ?? 0} / {config.duration} s
				</b>
				<small title={data?.hash}>
					{error ||
						(!data
							? "Starting two SUMO workers…"
							: (data.finished ? "Complete" : "Live lockstep") +
								" · seed " +
								config.seed +
								" · matched SHA-256 " +
								data.hash.slice(0, 10))}
				</small>
				<button
					type="button"
					aria-pressed={stats}
					className="ml-auto"
					onClick={() => show(!stats)}
				>
					Compare metrics
				</button>
			</div>
			<div className="pair">
				{scenes.map((scene, i) => {
					const arm = data?.arms[i],
						m = arm?.metrics.total;
					return (
						<section
							key={i === 0 ? "a" : "b"}
							className="arm"
							style={{ display: large !== -1 && large !== i ? "none" : "flex" }}
						>
							<div className="line">
								<b className={i ? "yellow" : "green"}>
									{i ? "B" : "A"} ·{" "}
									{controllerLabel(options, i ? config.b : config.a)}
								</b>
								<span className="ml-auto">{readable(arm?.signal.stage)}</span>
								<button
									type="button"
									title={large === i ? "Restore" : "Maximize"}
									onClick={() => maximize(large === i ? -1 : i)}
								>
									{large === i ? <Minimize /> : <Maximize />}
								</button>
							</div>
							<Canvas scene={scene} />
							<div className="values">
								{Object.entries({
									Active: arm?.vehicles.length,
									Pending: m?.pending,
								}).map(([name, value]) => (
									<div key={name}>
										<strong>{number(value)}</strong>
										<small>{name}</small>
									</div>
								))}
							</div>
							<p className="why">
								{arm && (
									<>
										<b>{number(arm.decision.time_s)} s</b> · {arm.decision.text}{" "}
										{arm.decision.execution}{" "}
										{arm.controller !== "native" && arm.decision.applied && (
											<b> · {readable(arm.decision.applied)}</b>
										)}
									</>
								)}
							</p>
						</section>
					);
				})}
			</div>
			{data && (
				<div className="liveDelta">
					{["mean_wait_s", "queue", "crossed"].map((k) => {
						const [a, b] = data.arms.map((r) => r.metrics.total[k]);
						const { change, better } = delta(k, a, b);
						return (
							<section key={k}>
								<div className="line">
									<small>{measures[k]}</small>
									<b
										className={
											"ml-auto " +
											(better == null ? "" : better ? "green" : "loss")
										}
									>
										B − A &nbsp;{signed(change)}
									</b>
								</div>
								<div>
									<b className="green">A &nbsp;{number(a)}</b> &nbsp; → &nbsp;{" "}
									<b className="yellow">B &nbsp;{number(b)}</b>
								</div>
							</section>
						);
					})}
				</div>
			)}
			{stats && data && (
				<Analytics
					options={options}
					config={config}
					data={data}
					samples={samples.current}
				/>
			)}
		</div>
	);
}
type Result = {
	scenario: string;
	side: string;
	metric: string;
	native: number | null;
	saturation?: number | null;
	adaptive: number | null;
	cyclic: number | null;
	actuated: number | null;
};
function Validation({ options }: { options: Options }) {
	const study = options.validation;
	if (!study) return null;
	return (
		<details className="validation">
			<summary>Phase 4.4.2 · Matched validation ranking</summary>
			<p>
				{study.criterion} AI results use selected checkpoints and are offline
				only.
			</p>
			<table>
				<thead>
					<tr>
						<th>Controller</th>
						<th>Delay (s)</th>
					</tr>
				</thead>
				<tbody>
					{[...study.rows]
						.sort((a, b) => a.delay_s - b.delay_s)
						.map((r) => (
							<tr key={r.id}>
								<td>
									{r.name} <Badges labels={r.badges} />
								</td>
								<td>{r.delay_s.toFixed(2)}</td>
							</tr>
						))}
				</tbody>
			</table>
		</details>
	);
}
type Qualified = {
	name: string;
	delay_s: number;
	veh_h: number;
	wait95_s: number;
};
function Qualification({ rows }: { rows: Qualified[] }) {
	if (!rows.length) return null;
	return (
		<details className="validation">
			<summary>Phase 4.4.6 · Development qualification · AI V3.1-B</summary>
			<p>
				100 matched cases · 10 profiles × 10 seeds · 900 s each. Only B-123
				independent is used live.
			</p>
			<table>
				<thead>
					<tr>
						<th>Controller or timing</th>
						<th>Inclusive delay (s)</th>
						<th>veh/h</th>
						<th>P95 wait (s)</th>
					</tr>
				</thead>
				<tbody>
					{rows.map((r) => (
						<tr key={r.name}>
							<td>{r.name}</td>
							<td>{r.delay_s.toFixed(3)}</td>
							<td>{r.veh_h.toFixed(2)}</td>
							<td>{r.wait95_s.toFixed(3)}</td>
						</tr>
					))}
				</tbody>
			</table>
		</details>
	);
}
function Bench({ options }: { options: Options }) {
	const [qualified, qualify] = useState<Qualified[]>([]),
		[rows, set] = useState<Result[]>(),
		[scenario, filter] = useState("all"),
		[side, choose] = useState("total"),
		[metric, measure] = useState("mean_inclusive_s"),
		[controller, pick] = useState("adaptive");
	useEffect(() => {
		const a = new AbortController();
		fetch(`${api}/benchmarks`, { signal: a.signal })
			.then((r) => r.json())
			.then((x) => {
				qualify(x.qualification ?? []);
				set(x.rows ?? []);
			})
			.catch(() => {
				if (!a.signal.aborted) set([]);
			});
		return () => a.abort();
	}, []);
	if (!rows) return <p>Checking demand hashes…</p>;
	if (!rows.length)
		return (
			<section className="lab research">
				<FinalEvaluation />
				<details className="validation">
					<summary>Previous experiments and development results</summary>
					<Qualification rows={qualified} />
					<Validation options={options} />
					<h2>Local rule-based results unavailable</h2>
					<p>
						From the project root run this PowerShell command and reopen
						Benchmarks.
					</p>
					<code>
						.\.venv\Scripts\python.exe -m benchmarks.saturation --workers 4
					</code>
				</details>
			</section>
		);
	const cases = rows.filter(
		(r) => r.side === side && (scenario === "all" || r.scenario === scenario),
	);
	const selected = cases.filter((r) => r.metric === metric);
	const value = (r: Result) =>
		r[controller as "adaptive" | "actuated" | "cyclic" | "saturation"] ?? null;
	const sum = (key: string) =>
		cases
			.filter((r) => r.metric === key)
			.reduce((n, r) => n + (value(r) ?? 0), 0);
	const up = delta(metric, 0, 0).up;
	return (
		<div className="lab research bench">
			<FinalEvaluation />
			<details className="validation">
				<summary>Previous experiments and development results</summary>
				<Qualification rows={qualified} />
				<Validation options={options} />
				<div className="line">
					<h2>Development benchmarks</h2>
					<small>
						Preliminary · 2 seeds (42, 123) · 900 s · extended · 0.5 s steps ·
						no warm-up or drain
					</small>
				</div>
				<div className="line setup">
					<Choice
						title={`Against ${controllerInfo(options, "native").name}`}
						items={controllers({
							...options,
							controllers: options.controllers.filter(
								(c) => c.id !== "native" && c.id in rows[0],
							),
						})}
						value={controller}
						select={pick}
					/>
					<Choice
						title="Scenario"
						items={{ all: "All profiles", ...choices(options.scenarios) }}
						value={scenario}
						select={filter}
					/>
					<Choice
						title="Direction"
						items={directions}
						value={side}
						select={(v) => {
							choose(v);
							if (
								[
									"collisions",
									"teleports",
									"uncleared",
									"safety_overrides",
								].includes(metric)
							)
								measure("mean_inclusive_s");
						}}
					/>
					<Choice
						title="Measure"
						items={Object.fromEntries(
							Object.entries(measures).filter(
								([k]) =>
									k !== "queue" &&
									(side === "total" ||
										![
											"collisions",
											"teleports",
											"uncleared",
											"safety_overrides",
										].includes(k)),
							),
						)}
						value={metric}
						select={measure}
					/>
				</div>
				<section>
					<div className="line">
						<b>
							{measures[metric]} · {up ? "higher" : "lower"} favored
						</b>
						<small>
							Change from {controllerInfo(options, "native").name} · equal seed
							means
						</small>
					</div>
					<table>
						<thead>
							<tr>
								<th>Profile</th>
								<th>{controllerLabel(options, "native")}</th>
								<th>{controllerLabel(options, controller)}</th>
								<th>Difference</th>
								<th>Change</th>
								<th>Relative change</th>
							</tr>
						</thead>
						<tbody>
							{selected.map((r) => {
								const d = delta(metric, r.native, value(r));
								return (
									<tr key={r.scenario}>
										<td>{readable(r.scenario)}</td>
										<Difference k={metric} a={r.native} b={value(r)} />
										<td>
											<div className="meter">
												<div
													style={{
														width: `${Math.min(100, Math.abs(d.pct ?? 0))}%`,
														background: d.better ? "var(--green)" : "#ff987e",
													}}
												/>
											</div>
										</td>
									</tr>
								);
							})}
						</tbody>
					</table>
					<p>
						Selected profiles · Sum of seed means · {sum("fairness_overrides")}{" "}
						fairness interventions · {sum("deadlines")} target excursions{" "}
						{side === "total" &&
							" · " +
								sum("collisions") +
								" collisions · " +
								sum("teleports") +
								" teleports"}
					</p>
					<small>
						Preliminary simulation results. A lower junction delay can conceal
						directional regressions. The detector covers 100 m. Bars cap at
						100%. Missing measurements and zero-denominator changes appear as
						dashes.
					</small>
				</section>
			</details>
		</div>
	);
}
export default function Research({ s }: { s: Session }) {
	if (!s.options) return <p>Connecting to local research data…</p>;
	return s.page === "bench" ? (
		<Bench options={s.options} />
	) : (
		<Compare options={s.options} />
	);
}
