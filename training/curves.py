"""Render local training CSVs to a standalone SVG, without plotting dependencies."""
import argparse
import csv
from pathlib import Path
from statistics import fmean


def render(directory: Path):
    def rows(name):
        with (directory / (name+".csv")).open(encoding="utf8") as file:
            return list(csv.DictReader(file))

    updates, progress, scores = map(rows, ("updates", "progress", "scores"))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 740">',
           '<rect width="100%" height="100%" fill="#101925"/>',
           '<g font-family="Segoe UI, sans-serif" fill="#eef5fc">',
           '<text x="36" y="47" font-size="26" font-weight="600">JunctionIQ   /   DQN diagnostics</text>',
           '<text x="36" y="75" font-size="14" fill="#adc3d4">Horizontal axis in environment transitions. '
           'Loss, gradient and value curves use a trailing 20-update mean.</text>']

    def panel(i, title, data, fields, smooth=1):
        left, top = 36+i%2*510, 113+i//2*201
        svg.append(f'<g transform="translate({left} {top})"><text font-size="16">{title}</text>')
        x = [int(d["step"]) for d in data]
        end = max(x)
        series = []
        for field in fields:
            values = [float(d[field]) for d in data]
            series.append([fmean(values[max(0, j+1-smooth):j+1]) for j in range(len(values))])
        low = min(map(min, series))
        high = max(map(max, series))
        for tick in range(3):
            y = 26+55*tick
            value = high-tick*(high-low)/2
            svg.append(f'<path d="M65 {y}h395" stroke="#314158"/>'
                       f'<text y="{y+5}" font-size="13" fill="#adc3d4">{value:.3g}</text>')
        for values, color in zip(series, ("#46edac", "#ffca65")):
            points = [(65+395*(step-x[0])/max(1, end-x[0]), 26+110*(high-v)/(high-low or 1))
                      for step, v in zip(x, values)]
            path = " ".join(f"{a:.1f},{b:.1f}" for a, b in points)
            svg.append(f'<polyline points="{path}" stroke="{color}" fill="none" stroke-width="2.5"/>')
            if len(points) < 10:
                svg.extend(f'<circle cx="{a}" cy="{b}" r="4" fill="{color}"/>' for a, b in points)
        svg.append(f'<text x="65" y="158" font-size="13">{x[0]}</text>'
                   f'<text x="460" y="158" text-anchor="end" font-size="13">{end}</text></g>')

    panel(0, "Exploration probability", progress, ["epsilon"])
    panel(1, "Greedy validation delay (s per due vehicle)", scores, ["delay"])
    panel(2, "Huber loss", updates, ["loss"], 20)
    panel(3, "Gradient norm before clipping", updates, ["grad"], 20)
    panel(4, "Q estimate (green) and target (gold)", updates, ["q", "target"], 20)
    panel(5, "Replay occupancy", progress, ["replay"])
    (directory/"curves.svg").write_text("\n".join(svg+["</g></svg>"]), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    render(parser.parse_args().directory)
