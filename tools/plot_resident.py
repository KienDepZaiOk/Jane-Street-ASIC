"""Draw a short annotated excerpt from the measured resident-program replay."""

import argparse
import json
from pathlib import Path


def render(trace):
    launches = trace["launches"]
    if len(launches) != 100:
        raise ValueError("Expected the full 100-launch replay")
    rows = launches[:4]
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 525">',
        '<style>text{font:13px monospace;fill:#153043}.title{font-weight:bold;font-size:16px}'
        'path{fill:none;stroke:#225b84;stroke-width:1.7}.trigger{stroke:#af481e}'
        '.guide{stroke:#879baa;stroke-dasharray:3 3}</style>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text class="title" x="16" y="23">One load, alternating START addresses · digital pin replay</text>',
    ]
    for index, row in enumerate(rows):
        y = 51 + index * 118
        duration = row["halted_ps"] - row["accepted_ps"]
        x = lambda ps: 155 + 906 * ps / duration
        name = "UART 8N1" if row["program"] == "uart" else "SPI match" if row["matched"] else "SPI mismatch"
        launch_cycles = row["edges_ps"][0][0] // 20000
        out.extend([
            f'<text class="title" x="16" y="{y}">{index + 1} · START {row["start"]} · {name}</text>',
            f'<text x="155" y="{y + 18}">Accepted → first bus edge: {launch_cycles} clocks · HALT at {duration / 1e6:g} µs</text>',
            f'<path class="guide" d="M155 {y + 25} v80 M1061 {y + 25} v80"/>',
        ])
        for track, (label, mask) in enumerate((("WAVE0", 1), ("SCK", 2), ("TRIGGER", 8))):
            base = y + 49 + 23 * track
            state = int(mask == 1)
            line = [f"M155 {base - 12 * state}"]
            for clock, pins in row["edges_ps"]:
                current = int(bool(pins & mask))
                if current != state:
                    line.append(f"H{x(clock):.2f} V{base - 12 * current}")
                    state = current
            line.append("H1061")
            css = ' class="trigger"' if mask == 8 else ""
            out.extend((f'<text x="16" y="{base}">{label}</text>', f'<path{css} d="{" ".join(line)}"/>'))
    return "\n".join([*out, "</svg>", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(render(json.loads(args.trace.read_text(encoding="utf-8"))).encode())


if __name__ == "__main__":
    main()
