import { useState } from "react";
import { sides } from "../types.ts";

import { duration as clock } from "./format.ts";
import { pretty, type EventRow } from "./data.ts";
import { request, useRead } from "./fetch.ts";
import { Table } from "./Tables.tsx";

export function Traffic({
	generation,
	now,
	live,
	pending,
	finished,
	restart,
	disabled,
}: {
	generation: number;
	now: number;
	live: boolean;
	disabled: boolean;
	pending: number;
	finished: boolean;
	restart: () => void;
}) {
	const [side, setSide] = useState("north");
	const [when, schedule] = useState("");
	const [rate, setRate] = useState("600"),
		[count, setCount] = useState("10");
	const [factor, multiply] = useState("2"),
		[seconds, duration] = useState("60");
	const [busy, setBusy] = useState(false),
		[note, tell] = useState(""),
		[error, fail] = useState("");
	const [revision, refresh] = useState(0);
	const events = useRead<EventRow[]>("/simulation/events", live, revision, 450);
	async function apply(op: string, value = 0, duration_s?: number) {
		if (busy) return;
		setBusy(true);
		fail("");
		tell("");
		try {
			const e = await request<EventRow>(
				`/simulation/events?generation=${generation}`,
				AbortSignal.timeout(15000),
				{
					approach: side,
					op,
					value,
					duration_s,
					time_s: when ? Number(when) : undefined,
				},
			);
			tell(
				`${pretty(e.approach)} · ${e.op} accepted${op === "inject" ? ` · ${value} vehicles` : ""} for ${e.time_s} s`,
			);
			refresh((n) => n + 1);
		} catch (e) {
			fail(String(e));
		} finally {
			setBusy(false);
		}
	}
	const log = events.data ?? [];
	const future = log.filter((e) => e.time_s > now);
	const active = log.filter((e) => e.time_s <= now);
	const paused = sides.filter(
		(a) =>
			active
				.filter(
					(e) => e.approach === a && ["rate", "pause", "resume"].includes(e.op),
				)
				.at(-1)?.op === "pause",
	);
	return (
		<>
			{finished && (
				<>
					<p>
						The horizon has been reached. Restart to change demand in a fresh
						run.
					</p>
					<button type="button" onClick={restart}>
						Restart simulation
					</button>
				</>
			)}
			<p>
				{pending} pending insertion · Paused approaches:{" "}
				{paused.join(", ") || "none"}
			</p>
			{active
				.filter((e) => e.duration_s && e.time_s + e.duration_s > now)
				.map((e) => (
					<p key={log.indexOf(e)}>
						{pretty(e.approach)} · {e.value}× surge until{" "}
						{clock(e.time_s + (e.duration_s ?? 0))}
					</p>
				))}
			{future.length > 0 && (
				<details open>
					<summary>Upcoming · {future.length}</summary>
					{future.map((e) => (
						<p key={log.indexOf(e)}>
							{clock(e.time_s)} · {pretty(e.approach)} · {e.op} {e.value || ""}
						</p>
					))}
				</details>
			)}
			<fieldset disabled={busy || disabled}>
				<div className="fields">
					<label>
						Approach
						<select value={side} onChange={(e) => setSide(e.target.value)}>
							{sides.map((s) => (
								<option key={s} value={s}>
									{pretty(s)}
								</option>
							))}
						</select>
					</label>
					<label>
						At simulation second
						<input
							placeholder="Now"
							type="number"
							step=".5"
							min={now}
							value={when}
							onChange={(e) => schedule(e.target.value)}
						/>
					</label>
				</div>
				<h3>Quick actions</h3>
				<div className="chips">
					{[10, 25].map((n) => (
						<button key={n} type="button" onClick={() => apply("inject", n)}>
							Inject {n}
						</button>
					))}
					<button type="button" onClick={() => apply("surge", 2, 60)}>
						2× for 60 s
					</button>
					<button type="button" onClick={() => apply("pause")}>
						Stop arrivals
					</button>
					<button type="button" onClick={() => apply("resume")}>
						Resume arrivals
					</button>
				</div>
				<h3>Custom demand</h3>
				<form
					onSubmit={(e) => {
						e.preventDefault();
						apply("rate", Number(rate));
					}}
				>
					<label>
						Vehicles / hour
						<input
							type="number"
							required
							min="0"
							max="6000"
							step="any"
							value={rate}
							onChange={(e) => setRate(e.target.value)}
						/>
					</label>
					<button type="submit">Set rate</button>
				</form>
				<form
					onSubmit={(e) => {
						e.preventDefault();
						apply("inject", Number(count));
					}}
				>
					<label>
						Vehicles
						<input
							type="number"
							required
							min="1"
							max="100"
							value={count}
							onChange={(e) => setCount(e.target.value)}
						/>
					</label>
					<button type="submit">Inject</button>
				</form>
				<form
					onSubmit={(e) => {
						e.preventDefault();
						apply("surge", Number(factor), Number(seconds));
					}}
				>
					<label>
						Multiplier
						<input
							type="number"
							required
							min="1.01"
							max="10"
							step="any"
							value={factor}
							onChange={(e) => multiply(e.target.value)}
						/>
					</label>
					<label>
						Duration (s)
						<input
							type="number"
							required
							min=".5"
							max="3600"
							step=".5"
							value={seconds}
							onChange={(e) => duration(e.target.value)}
						/>
					</label>
					<button type="submit">Surge</button>
				</form>
			</fieldset>
			<output className={error ? "danger" : "green"}>
				{error || note || events.error}
			</output>
			<p>
				Leave the timestamp blank for immediate changes. Scheduled actions use
				half-second steps. Injected vehicles can remain pending until SUMO finds
				space. Changes affect everyone.
			</p>
			<h3>Event history</h3>
			<Table
				columns={[
					"Time s",
					"Approach",
					"Change",
					"Value",
					"Length s",
					"Status",
				]}
				rows={(events.data ?? []).map((e) => [
					e.time_s,
					e.approach,
					e.op,
					e.op === "pause" || e.op === "resume" ? null : e.value,
					e.duration_s,
					e.time_s > now
						? "Scheduled"
						: e.duration_s && e.time_s + e.duration_s <= now
							? "Ended"
							: e.duration_s
								? "Active"
								: "Applied",
				])}
			/>
		</>
	);
}
