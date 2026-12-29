import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
	Crosshair,
	Maximize,
	Minimize,
	Minus,
	Plus,
	Scan,
	X,
} from "lucide-react";
import { Header, Controls } from "./Controls.tsx";
import { Sidebar } from "./Sidebar.tsx";
import { useSession, type Session } from "./useSession.ts";
import "./style.css";
import "./research.css";
const Diagnostics = lazy(() =>
	import("./Diagnostics.tsx").then((m) => ({ default: m.Diagnostics })),
);
const Research = lazy(() => import("./Research.tsx"));
import { layers } from "./render/layers.ts";
const Workspace = lazy(() =>
	import("./insights/Workspace.tsx").then((m) => ({ default: m.Workspace })),
);

function clock(s: number, precise = true) {
	const time = [Math.floor(s / 60), Math.floor(s % 60)]
		.map((n) => String(n).padStart(2, "0"))
		.join(":");
	return precise && s % 1 ? `${time}.5` : time;
}

function MapView({ session: s, hide }: { session: Session; hide: boolean }) {
	const host = useRef<HTMLDivElement>(null);
	const [full, setFull] = useState(false);
	const [failure, setFailure] = useState("");
	const scene = s.scene;
	useEffect(() => {
		let disposed = false,
			cleanup: (() => void) | undefined;
		if (host.current)
			scene
				.mount(host.current)
				.then((fn) => {
					if (disposed) fn();
					else cleanup = fn;
				})
				.catch((e) => setFailure(String(e)));
		const changed = () => setFull(!!document.fullscreenElement);
		document.addEventListener("fullscreenchange", changed);
		return () => {
			disposed = true;
			cleanup?.();
			document.removeEventListener("fullscreenchange", changed);
		};
	}, [scene]);
	const f = s.frame;
	return (
		<div className="map relative">
			<div className="absolute inset-0" ref={host} />
			{(!f || failure) && (
				<div className="loading">
					{failure ||
						s.status?.error ||
						(s.status?.state === "stopped"
							? "Simulation stopped · Reset to reconnect"
							: s.connection === "Reconnecting"
								? "Backend disconnected · Retrying…"
								: "Connecting to SUMO…")}
				</div>
			)}
			{f && (
				<div className="badge flex items-center">
					<i className={f.state === "running" ? "green" : "yellow"} />
					<b className="capitalize">{f.state}</b>
					<span>
						{clock(f.time_s, f.state !== "running")} / {clock(f.duration)}
					</span>
				</div>
			)}
			{!hide && (
				<div className="north">
					<span />N
				</div>
			)}
			{scene.layers.has("Occupancy") && (
				<div className="legend" role="status">
					Occupancy · mint &lt;40% · gold 40–74% · coral ≥75%
				</div>
			)}
			<Suspense fallback={null}>
				<Workspace key={s.status?.generation ?? 0} s={s} />
			</Suspense>
			{f && !s.expanded && (
				<Suspense fallback={null}>
					<Diagnostics key={f.generation} s={s} f={f} />
				</Suspense>
			)}
			<div className="camera">
				{(
					[
						["in", "Zoom in", Plus],
						["out", "Zoom out", Minus],
						["reset", "Reset camera", Crosshair],
						["fit", "Fit network", Scan],
					] as const
				).map(([id, name, Icon]) => (
					<button
						type="button"
						title={name}
						key={id}
						onClick={() => scene.camera.action(id)}
					>
						<Icon />
					</button>
				))}
				<button
					type="button"
					title="Fullscreen"
					onClick={(e) => {
						const action = document.fullscreenElement
							? document.exitFullscreen()
							: e.currentTarget.closest(".map")?.requestFullscreen();
						action?.catch(() => s.setError("Fullscreen is unavailable"));
					}}
				>
					{full ? <Minimize /> : <Maximize />}
				</button>
			</div>
		</div>
	);
}

function Dashboard() {
	const s = useSession();
	const dialog = useRef<HTMLDialogElement>(null);
	const [, redraw] = useState(0);
	const [hide, setHide] = useState(false);
	return (
		<>
			<Header session={s} settings={() => dialog.current?.showModal()} />
			{s.page === "live" ? (
				<>
					<Controls session={s} key={s.status?.generation ?? 0} />
					<main>
						<MapView session={s} hide={hide} />
						<Sidebar
							inspect={(approach) => s.scene.onSelect?.({ approach })}
							warnings={() => s.scene.workspace?.("Warnings")}
							f={s.frame}
							stats={s.stats}
						/>
					</main>
				</>
			) : (
				<Suspense fallback={<p>Loading workspace…</p>}>
					<Research s={s} />
				</Suspense>
			)}
			{s.error && (
				<div className="alert" role="alert">
					{s.error}
					<button type="button" title="Dismiss" onClick={() => s.setError("")}>
						<X />
					</button>
				</div>
			)}
			<dialog ref={dialog}>
				<div className="flex items-center justify-between">
					<h2>Settings</h2>
					<button
						type="button"
						title="Close"
						onClick={() => dialog.current?.close()}
					>
						<X />
					</button>
				</div>
				<label>
					<input
						type="checkbox"
						checked={!hide}
						onChange={(e) => setHide(!e.target.checked)}
					/>{" "}
					Show north indicator
				</label>
				<h3 className="mt-4">Diagnostic layers</h3>
				<div className="layerGrid">
					{layers.map((k) => (
						<label key={k}>
							<input
								type="checkbox"
								checked={s.scene.layers.has(k)}
								onChange={(e) => {
									if (e.target.checked) s.scene.layers.add(k);
									else s.scene.layers.delete(k);
									s.scene.camera.dirty = true;
									redraw((x) => x + 1);
								}}
							/>
							{k}
						</label>
					))}
				</div>
				<p>
					Occupancy uses vehicle length as a share of lane length. Labels move
					to the roadside and thin out at low zoom. Select a vehicle for its
					path.
				</p>
				<p>
					Scroll to zoom and drag to pan. Scenario, seed and duration changes
					reset the session for everyone. Press Enter to apply a number.
				</p>
				<p>
					{
						s.options?.controllers.find((c) => c.id === s.status?.controller)
							?.name
					}{" "}
					· {s.status?.network ?? "—"} network · 0.5 s steps
				</p>
			</dialog>
		</>
	);
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<Dashboard />);
