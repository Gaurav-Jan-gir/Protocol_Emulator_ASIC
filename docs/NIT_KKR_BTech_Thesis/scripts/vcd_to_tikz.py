#!/usr/bin/env python3
"""Parse real Icarus Verilog VCD files and render crisp TikZ waveform figures."""
import os

def parse_vcd(path, target_signals, t_start=0, t_end=None):
    """Return {signal_name: [(time_ps, val_str), ...]} for target_signals."""
    id_to_names = {}
    widths = {}
    in_defs = True
    events = {s: [] for s in target_signals}
    cur_t = 0
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if in_defs:
                if line.startswith('$var'):
                    parts = line.split()
                    if len(parts) >= 5:
                        width = int(parts[2])
                        vid = parts[3]
                        name = parts[4]
                        if name in target_signals:
                            id_to_names.setdefault(vid, []).append(name)
                            widths[name] = width
                elif line.startswith('$enddefinitions'):
                    in_defs = False
                continue

            if line.startswith('#'):
                cur_t = int(line[1:])
                if t_end is not None and cur_t > t_end:
                    break
            elif line.startswith('$'):
                continue
            elif line[0] in '01xzXZ':
                val = line[0].lower()
                vid = line[1:]
                if vid in id_to_names:
                    for name in id_to_names[vid]:
                        events[name].append((cur_t, val))
            elif line[0] in 'bB':
                parts = line[1:].split()
                if len(parts) == 2:
                    val, vid = parts[0].lower(), parts[1]
                    if vid in id_to_names:
                        for name in id_to_names[vid]:
                            events[name].append((cur_t, val))
    return events, widths


def fmt_hex(bstr):
    if any(c in bstr for c in ('x', 'z')):
        return 'X'
    try:
        return f"0x{int(bstr, 2):X}"
    except ValueError:
        return bstr


def render_vcd_tikz(out_tex, title, events, widths, sig_order, t_min, t_max, unit_label="ns"):
    """Emit a standalone-sized article TikZ waveform figure from VCD events."""
    n_sigs = len(sig_order)
    row_h = 0.72
    total_h = n_sigs * row_h + 1.0
    paper_h = round(total_h * 0.42 + 0.5, 2)
    x_span = 14.0

    def tx(t):
        t_clamped = max(t_min, min(t_max, t))
        return 2.6 + (t_clamped - t_min) / float(t_max - t_min) * x_span

    lines = [
        r"\documentclass{article}",
        rf"\usepackage[margin=0.08in,paperwidth=9.2in,paperheight={paper_h}in]{{geometry}}",
        r"\pagestyle{empty}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{tikz}",
        r"\begin{document}",
        r"\centering",
        r"\begin{tikzpicture}[",
        r"    scale=0.92, transform shape,",
        r"    lbl/.style={font=\scriptsize\ttfamily, anchor=east},",
        r"    bit1/.style={line width=1.1pt, blue!75!black},",
        r"    bus/.style={line width=1.0pt, purple!75!black, fill=purple!6},",
        r"    busval/.style={font=\tiny\ttfamily, text=black!85}",
        r"]",
        rf"\node[font=\footnotesize\bfseries\sffamily, text=black!85] at ({2.6 + x_span/2:.2f}, {n_sigs*row_h + 0.55:.2f}) {{{title}}};",
    ]

    # Time grid
    n_ticks = 7
    for i in range(n_ticks + 1):
        t_val = t_min + i * (t_max - t_min) / n_ticks
        x = tx(t_val)
        lines.append(rf"\draw[gray!20, thin] ({x:.3f}, 0.1) -- ({x:.3f}, {n_sigs*row_h + 0.15:.2f});")
        t_ns = t_val / 1000.0
        lines.append(rf"\node[font=\tiny\sffamily, text=gray!75!black] at ({x:.3f}, -0.05) {{{t_ns:.0f} {unit_label}}};")

    for idx, (sig_key, disp_name) in enumerate(sig_order):
        y_base = (n_sigs - 1 - idx) * row_h + 0.25
        y_hi = y_base + 0.42
        y_lo = y_base
        y_mid = (y_hi + y_lo) / 2.0
        lines.append(rf"\node[lbl] at (2.45, {y_mid:.2f}) {{{disp_name}}};")

        ev = events.get(sig_key, [])
        # Build segments within [t_min, t_max]
        cur_val = '0'
        segs = []
        for t, v in ev:
            if t <= t_min:
                cur_val = v
            else:
                break
        prev_t = t_min
        for t, v in ev:
            if t <= t_min:
                continue
            if t >= t_max:
                break
            if v != cur_val:
                segs.append((prev_t, t, cur_val))
                cur_val = v
                prev_t = t
        segs.append((prev_t, t_max, cur_val))

        w = widths.get(sig_key, 1)
        if w == 1:
            path_pts = []
            for s_t, e_t, v in segs:
                y = y_hi if v == '1' else y_lo
                x1, x2 = tx(s_t), tx(e_t)
                if not path_pts:
                    path_pts.append(f"({x1:.3f}, {y:.3f})")
                else:
                    path_pts.append(f"({x1:.3f}, {y:.3f})")
                path_pts.append(f"({x2:.3f}, {y:.3f})")
            color = "black!60" if "clk" in sig_key else ("green!55!black" if sig_key in ("rst_n", "ena") else "blue!75!black")
            lines.append(rf"\draw[line width=1.0pt, {color}] " + " -- ".join(path_pts) + ";")
        else:
            for s_t, e_t, v in segs:
                x1, x2 = tx(s_t), tx(e_t)
                if x2 - x1 < 0.04:
                    continue
                d = min(0.06, (x2 - x1) / 3.0)
                lines.append(
                    rf"\draw[bus] ({x1:.3f},{y_mid:.3f}) -- ({x1+d:.3f},{y_hi:.3f}) -- ({x2-d:.3f},{y_hi:.3f}) -- ({x2:.3f},{y_mid:.3f}) -- ({x2-d:.3f},{y_lo:.3f}) -- ({x1+d:.3f},{y_lo:.3f}) -- cycle;"
                )
                if x2 - x1 > 0.55:
                    lines.append(rf"\node[busval] at ({(x1+x2)/2:.3f}, {y_mid:.3f}) {{{fmt_hex(v)}}};")

    lines.extend([r"\end{tikzpicture}", r"\end{document}"])
    os.makedirs(os.path.dirname(out_tex), exist_ok=True)
    with open(out_tex, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {out_tex}")


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    # 1. proto_engine_test.vcd
    vcd1 = os.path.join(base, "Protocol_Emulator_ASIC", "proto_engine_test.vcd")
    sigs1 = ["clk", "rst_n", "en", "pc_out", "imem_inst", "reg_x", "reg_y", "virt_out"]
    ev1, w1 = parse_vcd(vcd1, set(sigs1), t_start=0, t_end=800000)
    render_vcd_tikz(
        os.path.join(base, "NIT_KKR_BTech_Thesis", "figures", "src", "vcd_proto_engine.tex"),
        r"Actual Icarus Verilog VCD Trace: \texttt{proto\_engine\_test.vcd} (0--800 ns)",
        ev1, w1,
        [("clk", "clk"), ("rst_n", "rst\\_n"), ("en", "en"), ("pc_out", "pc\\_out[4:0]"),
         ("imem_inst", "imem\\_inst[15:0]"), ("reg_x", "reg\\_x[15:0]"),
         ("reg_y", "reg\\_y[15:0]"), ("virt_out", "virt\\_out[3:0]")],
        0, 800000
    )

    # 2. tinytapeout_top.vcd
    vcd2 = os.path.join(base, "Protocol_Emulator_ASIC", "tinytapeout_top.vcd")
    sigs2 = ["clk", "ena", "rst_n", "host_cs_n", "host_sclk", "host_mosi", "host_miso", "readback_val"]
    ev2, w2 = parse_vcd(vcd2, set(sigs2), t_start=0, t_end=3500000)
    render_vcd_tikz(
        os.path.join(base, "NIT_KKR_BTech_Thesis", "figures", "src", "vcd_tinytapeout_top.tex"),
        r"Actual Icarus Verilog VCD Trace: \texttt{tinytapeout\_top.vcd} (0--3500 ns)",
        ev2, w2,
        [("clk", "clk"), ("ena", "ena"), ("rst_n", "rst\\_n"), ("host_cs_n", "host\\_cs\\_n"),
         ("host_sclk", "host\\_sclk"), ("host_mosi", "host\\_mosi"),
         ("host_miso", "host\\_miso"), ("readback_val", "readback\\_val[15:0]")],
        0, 3500000
    )
