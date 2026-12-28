import { type Packet, type Analytics, type Status, sides } from "./types.ts";

export class Cursor {
	generation = 0;
	seq = 0;
	accept(m: Packet) {
		if (
			m.version !== "2.1" ||
			m.seq <= this.seq ||
			m.generation < this.generation
		)
			return false;
		if (
			m.generation !== this.generation &&
			m.kind !== "static" &&
			m.kind !== "status"
		)
			return false;
		this.generation = m.generation;
		this.seq = m.seq;
		return true;
	}
}
export const retryMs = (n: number) => Math.min(10000, 500 * 2 ** n);
export function subscribe(
	url: string,
	receive: (packet: Packet) => void,
	offline: () => void,
	open: () => void,
	create = (u: string) => new WebSocket(u),
) {
	let disposed = false,
		retries = 0,
		socket: WebSocket,
		timer: ReturnType<typeof setTimeout>;
	function connect() {
		const cursor = new Cursor();
		const ws = create(url);
		socket = ws;
		ws.onopen = () => {
			if (!disposed) open();
		};
		ws.onmessage = (e) => {
			if (disposed || ws !== socket) return;
			try {
				const packet = JSON.parse(e.data) as Packet;
				if (packet.version !== "2.1") {
					ws.close();
					return;
				}
				if (cursor.accept(packet)) {
					retries = 0;
					receive(packet);
				}
			} catch {
				ws.close();
			}
		};
		ws.onclose = () => {
			if (disposed || ws !== socket) return;
			offline();
			timer = setTimeout(connect, retryMs(retries++));
		};
	}
	connect();
	return () => {
		disposed = true;
		clearTimeout(timer);
		socket.close();
	};
}
export function metrics(a: Analytics) {
	const queues = sides.map((s) => a.approaches[s].queue);
	return { ...a.intersection, queues, max: Math.max(1, ...queues) };
}
export function playback(s: Status["state"]) {
	return s === "running"
		? "pause"
		: s === "finished"
			? "restart"
			: s === "paused"
				? "start"
				: "reset";
}
export function command(action: string, generation: number) {
	return `/simulation/${action}?generation=${generation}`;
}
