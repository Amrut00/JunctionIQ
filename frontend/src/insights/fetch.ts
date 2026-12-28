import { useState, useEffect } from "react";
import { api } from "../useSession.ts";
import { appendSeries, type PointSample } from "./data.ts";

export async function request<T>(
	path: string,
	signal?: AbortSignal,
	body?: object,
): Promise<T> {
	const response = await fetch(api + path, {
		signal,
		...(body
			? {
					method: "POST",
					headers: { "Content-Type": "application/json" },
					body: JSON.stringify(body),
				}
			: {}),
	});
	const data = await response.json();
	if (!response.ok)
		throw Error(
			data.fields?.[0]?.message || data.error || "Unable to retrieve data",
		);
	return data;
}

// Single in-flight read. Only the visible panel subscribes to detailed queries.
export function useRead<T>(
	path: string,
	live: boolean,
	refresh: number,
	delay = 1000,
) {
	const [state, set] = useState<{ path: string; data?: T; error?: string }>({
		path: "",
	});
	useEffect(() => {
		if (!path) return;
		const ctrl = new AbortController();
		let timer: ReturnType<typeof setTimeout>;
		async function read() {
			try {
				const data = await request<T>(path, ctrl.signal);
				if (!ctrl.signal.aborted) set({ path, data });
			} catch (e) {
				if (!ctrl.signal.aborted) set({ path, error: String(e) });
			}
			if (live && !ctrl.signal.aborted) timer = setTimeout(read, delay);
		}
		if (refresh >= 0) read();
		return () => {
			ctrl.abort();
			clearTimeout(timer);
		};
	}, [path, live, refresh, delay]);
	return state.path === path ? state : { path };
}

export function useSeries(generation: number, live: boolean, refresh: number) {
	const [samples, set] = useState<PointSample[]>([]);
	const [error, fail] = useState("");
	useEffect(() => {
		const ctrl = new AbortController();
		let timer: ReturnType<typeof setTimeout>;
		let buffer: PointSample[] = [];
		async function read() {
			try {
				const after = buffer.at(-1)?.time_s ?? 0;
				const data = await request<{ samples: PointSample[] }>(
					`/analytics/series?generation=${generation}&after=${after}`,
					ctrl.signal,
				);
				if (ctrl.signal.aborted) return;
				buffer = appendSeries(buffer, data.samples);
				set(buffer);
				fail("");
			} catch (e) {
				if (!ctrl.signal.aborted) fail(String(e));
			}
			if (live && !ctrl.signal.aborted) timer = setTimeout(read, 800);
		}
		if (refresh >= 0) read();
		return () => {
			ctrl.abort();
			clearTimeout(timer);
		};
	}, [generation, live, refresh]);
	return { samples, error };
}
