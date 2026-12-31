export function Badges({ labels }: { labels?: string[] }) {
	return labels?.map((label) => (
		<span className="policyBadge" data-badge={label} key={label}>
			{label}
		</span>
	));
}
