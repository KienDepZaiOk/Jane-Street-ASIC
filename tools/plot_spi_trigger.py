"""Render measured SPI trigger transitions from the pin-level replay."""

import argparse
from html import escape
import json
from pathlib import Path


def panel(case, title, top):
    release = case["selected_to_release_ps"]
    # Give both one-byte transfers the same width. Each panel labels its own time scale.
    x = lambda ps: 140 + 915 * ps / release
    elements = [f'<text class="heading" x="16" y="{top}">{escape(title)}</text>',
                f'<text x="16" y="{top + 22}">{case["half_cycles"]} clocks/half-bit · '
                f'peer 0x{case["response"]:02X} · (reply &amp; 0x{case["mask"]:02X}) = '
                f'0x{case["expected"] & case["mask"]:02X}</text>']
    for marker, label in ((0, "CS asserted"), (release, "CS released")):
        px = x(marker)
        elements.extend([f'<path class="guide" d="M{px:.2f} {top + 42} v107"/>',
                         f'<text class="marker" x="{px + (-8 if marker else 6):.2f}" '
                         f'y="{top + 38}" text-anchor="{("end" if marker else "start")}">{label}</text>'])
    tail = max(release + 160000, int(release * 1.085))
    for index, (label, mask) in enumerate((("CS_N", 1), ("SCK", 2), ("MOSI", 4), ("TRIGGER", 8))):
        rows = [(time, bool(pins & mask)) for time, pins in case["transitions_ps"] if 0 <= time <= tail]
        assert rows[0][0] == 0, "Trace must contain the CS assertion at its origin"
        base = top + 62 + index * 25
        high = lambda state: base - 13 * state
        previous = rows[0][1]
        line = [f"M{x(0):.2f} {high(previous)}"]
        for time, state in rows[1:]:
            if state != previous:
                line.append(f"H{x(time):.2f} V{high(state)}")
                previous = state
        line.append(f"H{x(tail):.2f}")
        style = ' class="trigger"' if mask == 8 else ""
        elements.extend([f'<text x="16" y="{base}">{label}</text>', f'<path{style} d="{" ".join(line)}"/>'])
    elements.append(f'<text x="140" y="{top + 166}">0 µs</text>')
    elements.append(f'<text x="{x(release):.2f}" y="{top + 166}" text-anchor="end">{release / 1e6:g} µs</text>')
    return "\n".join(elements)


def render(trace):
    cases = [case for case in trace if case["mode"] == 0]
    hit = next(case for case in cases if case["mask"] == 255 and case["match"])
    different = next(case for case in cases if case["mask"] == 255 and not case["match"])
    reloaded = next(case for case in cases if case["mask"] != 255 and case["response"] == hit["response"])
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1165 620">\n'
        '<style>text{font:13px monospace;fill:#13263a}.heading{font-weight:bold;font-size:17px}'
        'path{fill:none;stroke:#1d547e;stroke-width:1.5}.guide{stroke:#8797a5;stroke-dasharray:3 3}'
        '.trigger{stroke:#ac4719;stroke-width:2.4}.marker{fill:#425b72}</style>\n'
        '<rect width="100%" height="100%" fill="#fff"/>\n'
        '<text class="heading" x="16" y="24">Firmware-defined SPI trigger · measured digital pin simulation</text>\n'
        + panel(hit, "A · Match, 160 ns trigger pulse", 56) + "\n"
        + panel(different, "B · Different response, same SPI edge schedule", 248) + "\n"
        + panel(reloaded, "C · Same response as A after reprogramming, trigger stays low", 440)
        + "\n</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text(encoding="utf-8"))
    args.output.write_bytes(render(trace).encode("utf-8"))


if __name__ == "__main__":
    main()
