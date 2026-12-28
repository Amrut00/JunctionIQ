export const duration = (s: number) =>
	String(Math.floor(s / 60)).padStart(2, "0") +
	":" +
	String(Math.floor(s % 60)).padStart(2, "0") +
	(s % 1 ? ".5" : "");
export const fmt = (n: number | null | undefined, unit = "") =>
	n == null
		? "—"
		: unit === " s" && n >= 60
			? `${Math.floor(n / 60)}m ${Number((n % 60).toFixed(2))}s`
			: Number(n.toFixed(2)) + unit;
