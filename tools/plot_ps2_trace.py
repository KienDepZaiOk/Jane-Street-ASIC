"""Render the captured I²C and PS/2 pin events as a standalone SVG."""

import argparse
from html import escape
import json
from pathlib import Path


def panel(rows, title, top, annotations):
    first = rows[0][0]
    span = rows[-1][0] - first

    def x(time):
        return 85 + (time - first) * 1010 / span

    parts = [f'<text x="12" y="{top}">{escape(title)}</text>']
    for bit, name in enumerate(("DATA", "CLK")):
        baseline = top + 75 + bit * 38
        previous = (rows[0][2] >> bit) & 1
        path = [f'M85 {baseline - 18 * previous}']
        for time, _, bus, *_ in rows[1:]:
            level = (bus >> bit) & 1
            path.extend((f'H{x(time):.2f}', f'V{baseline - 18 * level}'))
        parts.extend([f'<text x="12" y="{baseline}">{name}</text>',
                      f'<path d="{" ".join(path)}"/>'])
    for index, (event, label) in enumerate(annotations):
        time = next(t for t, name, *_ in rows if name == event)
        mark = x(time)
        line_y = top + 26 + (index % 2) * 16
        parts.extend([f'<text x="{min(mark + 4, 1050):.2f}" y="{line_y}">{escape(label)}</text>',
                      f'<path class="guide" d="M{mark:.2f} {line_y + 3} V{top + 115}"/>'])
    parts.append(f'<text x="85" y="{top + 140}">0 to {span / 1000:.1f} µs, relative to the first recorded event</text>')
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text())
    sample = trace["ps2"][0]
    panels = [panel(trace["i2c"], "I²C write: address 0x52, data 0x96", 50,
                    [("I2C bus edge", "START")]),
              panel(sample["edges"], "PS/2 Echo: command 0xEE and reply 0xEE", 225,
                    [("host inhibits clock", "Host inhibit"), ("request to send", "Request to send"),
                     ("peer ACK setup", "ACK"), ("reply falling edge", "Reply")])]
    args.output.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1140 390">\n'
        '<style>text{font:14px monospace;fill:#17253b}path{fill:none;stroke:#075c83;stroke-width:1.5}'
        '.guide{stroke:#788799;stroke-dasharray:3 3}</style>\n'
        '<rect width="1140" height="390" fill="white"/>\n'
        '<text x="12" y="24">Same physical open-drain pins, reprogrammed through the loader</text>\n'
        + "\n".join(panels) + "\n</svg>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
