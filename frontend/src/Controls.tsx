import { useState } from "react";
import {
	ChartNoAxesColumn,
	ChevronDown,
	GitCompare,
	Pause,
	Play,
	RotateCcw,
	Settings,
	StepForward,
} from "lucide-react";
import type { Session } from "./useSession.ts";
import { Badges } from "./Badges.tsx";
import { playback } from "./protocol.ts";

const label = (s: string) =>
	s === "uturn_heavy"
		? "U-turn heavy"
		: s[0].toUpperCase() + s.slice(1).replaceAll("_", " ");
export function Header({
	session,
	settings,
}: {
	session: Session;
	settings: () => void;
}) {
	return (
		<header className="flex items-center">
			<div className="brand flex items-center">
				<img src="/logo.svg" alt="" />
				<strong>
					Junction<span>IQ</span>
				</strong>
			</div>
			<nav className="flex h-full items-center">
				<button
					type="button"
					aria-pressed={session.page === "live" && !session.expanded}
					onClick={() => {
						session.setPage("live");
						session.expand(false);
						session.scene.workspace?.("hide");
					}}
				>
					Simulation
				</button>
				<button
					type="button"
					aria-pressed={session.page === "live" && session.expanded}
					onClick={() => {
						session.setPage("live");
						session.expand(true);
					}}
				>
					Analytics
				</button>
				<button
					type="button"
					aria-pressed={session.page === "compare"}
					onClick={() => session.setPage("compare")}
				>
					<GitCompare />
					Compare
				</button>
				<button
					type="button"
					aria-pressed={session.page === "bench"}
					onClick={() => session.setPage("bench")}
				>
					<ChartNoAxesColumn />
					Benchmarks
				</button>
			</nav>
			<div className="ml-auto flex items-center gap-3 connection">
				<i
					className={
						session.connection === "SUMO connected" ? "green" : "yellow"
					}
				/>
				{session.connection}
			</div>
			<button
				type="button"
				className="settings"
				title="Settings"
				onClick={settings}
			>
				<Settings />
			</button>
		</header>
	);
}
function NumberField({
	name,
	initial,
	max,
	commit,
}: {
	name: string;
	initial: number;
	max: number;
	commit: (n: number) => void;
}) {
	const [value, set] = useState(String(initial));
	const seed = name === "Seed";
	return (
		<label>
			{name}
			<input
				aria-label={name}
				type="number"
				min={seed ? 0 : 0.5}
				step={seed ? 1 : 0.5}
				required
				max={max}
				value={value}
				onChange={(e) => set(e.target.value)}
				onKeyDown={(e) => {
					if (e.key === "Enter") e.currentTarget.blur();
				}}
				onBlur={(e) => {
					if (!e.target.checkValidity()) {
						e.target.reportValidity();
						set(String(initial));
					} else if (Number(value) !== initial) {
						commit(Number(value));
						set(String(initial));
					}
				}}
			/>
		</label>
	);
}
export function Controls({ session: s }: { session: Session }) {
	const { status: f, send, options } = s;
	const running = f?.state === "running";
	const selected = options?.controllers.find((c) => c.id === f?.controller);
	function init(change: object) {
		if (f)
			send("initialize", {
				scenario: f.scenario,
				seed: f.seed,
				duration: f.duration,
				network: f.network,
				controller: f.controller,
				...change,
			});
	}
	return (
		<fieldset className="toolbar flex items-center" disabled={s.pending || !f}>
			<label>
				Scenario
				<div className="choice">
					<select
						aria-label="Scenario"
						value={f?.scenario ?? ""}
						onChange={(e) => init({ scenario: e.target.value })}
					>
						{options?.scenarios.map((v) => (
							<option value={v} key={v}>
								{label(v)}
							</option>
						))}
					</select>
					<ChevronDown />
				</div>
			</label>
			<label title="Changing controller starts a fresh paused episode for everyone">
				Controller
				<div className="choice policyChoice">
					<div className="policyTags" title={selected?.description}>
						<Badges labels={selected?.badges} />
					</div>
					<select
						aria-label="Controller"
						title={
							(selected?.description ?? "") +
							" Changing controller restarts the simulation."
						}
						value={f?.controller ?? "native"}
						onChange={(e) =>
							init({ controller: e.target.value, network: "extended" })
						}
					>
						{options?.controllers
							.filter((c) => c.live || c.unavailable)
							.map((c) => (
								<option
									disabled={!!c.unavailable}
									title={c.unavailable ?? c.description}
									key={c.id}
									value={c.id}
								>
									{c.name}
									{c.unavailable && ` · ${c.unavailable}`}
								</option>
							))}
					</select>
					<ChevronDown />
				</div>
			</label>
			<NumberField
				name="Seed"
				initial={f?.seed ?? 42}
				max={2147483647}
				commit={(seed) => init({ seed })}
			/>
			<NumberField
				name="Duration (s)"
				initial={f?.duration ?? 900}
				max={3600}
				commit={(duration) => init({ duration })}
			/>
			<div className="actions ml-auto flex items-center">
				<label>
					Speed
					<div className="choice">
						<select
							aria-label="Speed"
							disabled={!s.scene.source || f?.state === "finished"}
							value={f?.speed ?? 1}
							onChange={(e) => send("speed", { speed: Number(e.target.value) })}
						>
							{options?.speeds.map((v) => (
								<option value={v} key={v}>
									{v}×
								</option>
							))}
						</select>
						<ChevronDown />
					</div>
				</label>
				<button
					type="button"
					title="Reset simulation"
					onClick={() => send("reset")}
				>
					<RotateCcw />
				</button>
				{f?.state === "paused" && (
					<button
						type="button"
						title="Single step"
						onClick={() => send("step")}
					>
						<StepForward />
					</button>
				)}
				<button
					type="button"
					className="primary"
					onClick={() => f && send(playback(f.state))}
				>
					{running ? (
						<Pause fill="currentColor" />
					) : (
						<Play fill="currentColor" />
					)}
					{running
						? "Pause"
						: f?.state === "finished"
							? "Restart"
							: !f || f.state === "paused"
								? "Play"
								: "Reset"}
				</button>
			</div>
		</fieldset>
	);
}
