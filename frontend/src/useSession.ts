import { useEffect, useState, useRef } from "react";
import { command, subscribe } from "./protocol.ts";
import type { Status, Frame, Action, Options, Analytics } from "./types.ts";
import { Scene } from "./render/scene.ts";

export const api = (
	import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");
const ws = import.meta.env.VITE_WS_URL || `${api.replace(/^http/, "ws")}/ws`;

export function useSession() {
	const [page, setPage] = useState("live");
	const [expanded, expand] = useState(false);
	const [scene] = useState(() => new Scene());
	const [options, setOptions] = useState<Options>();
	const [frame, setFrame] = useState<Frame>();
	const [status, setStatus] = useState<Status>();
	const [stats, setStats] = useState<Analytics>();
	const [error, setError] = useState("");
	const [connection, setConnection] = useState("Connecting");
	const [pending, setPending] = useState(false);
	const generation = useRef(0),
		busy = useRef(false);
	useEffect(() => {
		scene.report = setFrame;
		const abort = new AbortController();
		function clear() {
			scene.reset();
			setStats(undefined);
			setFrame(undefined);
			setStatus(undefined);
		}
		const connect = () =>
			subscribe(
				ws,
				(m) => {
					generation.current = m.generation;
					if (m.kind === "static") {
						clear();
						scene.reset(m.data);
						setError("");
					} else if (m.kind === "analytics") {
						scene.stats = m.data;
						setStats(m.data);
					} else if (m.kind === "frame") {
						const f = m.data;
						scene.timeline.push(f, performance.now());
						setConnection("SUMO connected");
						if (
							f.state !== "running" ||
							!scene.frame ||
							scene.frame.speed !== f.speed ||
							scene.frame.state !== f.state
						)
							setStatus(f);
					} else {
						clear();
						setStatus(m.data);
						setConnection(m.data.state === "error" ? "SUMO error" : "Stopped");
					}
				},
				() => {
					clear();
					setConnection("Reconnecting");
				},
				() => {
					fetch(`${api}/scenarios`, { signal: abort.signal })
						.then(async (r) => {
							if (!r.ok) throw Error();
							setOptions(await r.json());
						})
						.catch(() => {
							if (!abort.signal.aborted)
								setError("Unable to load scenarios. Reload to retry.");
						});
				},
			);
		let unsubscribe = connect();
		const hide = () => {
			unsubscribe();
			clear();
		};
		const show = (e: PageTransitionEvent) => {
			if (e.persisted) {
				unsubscribe();
				unsubscribe = connect();
			}
		};
		window.addEventListener("pagehide", hide);
		window.addEventListener("pageshow", show);
		return () => {
			window.removeEventListener("pagehide", hide);
			window.removeEventListener("pageshow", show);
			abort.abort();
			unsubscribe();
			scene.report = undefined;
		};
	}, [scene]);
	async function send(action: Action, body?: object) {
		if (!status || busy.current || generation.current !== status.generation)
			return;
		if (
			status.state === "finished" &&
			["initialize", "reset", "restart"].includes(action)
		) {
			if (
				confirm("Export the completed report before replacing this episode?")
			) {
				try {
					const r = await fetch(
						`${api}/analytics/report?generation=${status.generation}`,
					);
					if (!r.ok) throw Error();
					const { exportReport } = await import("./insights/data.ts");
					exportReport(await r.json(), "json");
				} catch {
					setError("Could not export the report. Episode preserved.");
					return;
				}
			} else if (!confirm("Replace the completed episode without exporting?"))
				return;
			if (generation.current !== status.generation || busy.current) return;
		}
		busy.current = true;
		setPending(true);
		setError("");
		try {
			const response = await fetch(api + command(action, status.generation), {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify(body),
				signal: AbortSignal.timeout(45000),
			});
			if (!response.ok) {
				const e = await response.json();
				throw Error(e.fields?.[0]?.message || e.error || "Command rejected");
			}
		} catch (e) {
			setError(e instanceof Error ? e.message : "Unable to contact SUMO");
		} finally {
			busy.current = false;
			setPending(false);
		}
	}
	return {
		page,
		setPage,
		expanded,
		expand,
		status,
		frame,
		stats,
		scene,
		options,
		connection,
		error,
		pending,
		send,
		setError,
	};
}
export type Session = ReturnType<typeof useSession>;
