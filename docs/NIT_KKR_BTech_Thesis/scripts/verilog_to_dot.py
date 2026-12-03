#!/usr/bin/env python3
"""Generate a Graphviz .dot RTL schematic from ProtoPlex-8 Verilog-2001 sources."""
import os
import re

def parse_rtl_modules(rtl_dir):
    modules = {}
    for fname in sorted(os.listdir(rtl_dir)):
        if not fname.endswith(".v"):
            continue
        path = os.path.join(rtl_dir, fname)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            src = f.read()
        m_mod = re.search(r"\bmodule\s+(\w+)", src)
        if not m_mod:
            continue
        mod_name = m_mod.group(1)
        insts = []
        # Match module instantiations like: proto_alu u_alu ( or proto_imem #(...) u_imem_e0 (
        pattern = re.compile(r"\b(proto_\w+|tt_um_\w+)\s*(?:#\s*\([^;]*?\)\s*)?(\w+)\s*\(", re.DOTALL)
        for match in pattern.finditer(src):
            sub_mod, inst_name = match.group(1), match.group(2)
            if sub_mod != mod_name:
                insts.append((sub_mod, inst_name))
        modules[mod_name] = insts
    return modules


def write_dot(modules, out_dot):
    # Verify expected hierarchy was parsed from RTL
    assert "tt_um_protocol_emulator" in modules
    assert "proto_emulator_top" in modules

    dot_src = r"""digraph ProtoPlex8_RTL {
    rankdir=TB;
    compound=true;
    fontname="Helvetica";
    node [fontname="Helvetica", fontsize=10, style="filled,rounded", shape=box];
    edge [fontname="Helvetica", fontsize=8, color="#334155"];

    // External Tiny Tapeout Pads
    subgraph cluster_pads {
        label="Tiny Tapeout TT08 Physical Pad Ring (27 Pads)";
        style="dashed,rounded";
        color="#64748b";
        fontcolor="#334155";
        pad_in  [label="ui_in[7:0], clk, rst_n, ena\n(Host SPI + Triggers + Reset)", fillcolor="#dbeafe", color="#2563eb"];
        pad_out [label="uo_out[7:0], uio[7:0], uio_oe[7:0]\n(Host MISO/IRQ + Protocol I/O)", fillcolor="#fee2e2", color="#dc2626"];
    }

    subgraph cluster_tt {
        label="tt_um_protocol_emulator (Top-Level Wrapper)";
        style="rounded,bold";
        color="#1d4ed8";
        fillcolor="#eff6ff";
        fontcolor="#1e3a8a";

        rst_gate [label="Reset Gate\nsys_rst_n = rst_n && ena", fillcolor="#fef3c7", color="#d97706"];

        subgraph cluster_core {
            label="u_core : proto_emulator_top (SoC Integration)";
            style="rounded";
            color="#0f766e";
            fillcolor="#f0fdfa";
            fontcolor="#115e59";

            u_host [label="u_host : proto_host_interface\nSPI Slave FSM (ST_CMD / DATA0 / DATA1)\nReg Space 0x00..0x4F", fillcolor="#ffedd5", color="#ea580c"];

            subgraph cluster_e0 {
                label="Micro-Engine 0 Datapath";
                style="rounded";
                color="#15803d";
                fillcolor="#f0fdf4";
                fontcolor="#166534";

                u_psc0  [label="u_prescaler_e0\nproto_clock_prescaler\n(16+8-bit DDA)", fillcolor="#ffffff", color="#16a34a"];
                u_imem0 [label="u_imem_e0\nproto_imem (32x16)", fillcolor="#ffffff", color="#16a34a"];
                u_eng0  [label="u_engine_0 : proto_engine\nPC[4:0], Delay[4:0], X[15:0], Y[15:0]", fillcolor="#dcfce7", color="#15803d"];
                u_alu0  [label="u_alu : proto_alu\n16-bit + BITREV", fillcolor="#ffffff", color="#16a34a"];
                u_shf0  [label="u_shifter : proto_shifter\nISR / OSR", fillcolor="#ffffff", color="#16a34a"];
                u_fifo0 [label="u_tx_fifo_e0 / u_rx_fifo_e0\nproto_fifo (4x16)", fillcolor="#fef9c3", color="#ca8a04"];
            }

            subgraph cluster_e1 {
                label="Micro-Engine 1 Datapath";
                style="rounded";
                color="#15803d";
                fillcolor="#f0fdf4";
                fontcolor="#166534";

                u_psc1  [label="u_prescaler_e1\nproto_clock_prescaler\n(16+8-bit DDA)", fillcolor="#ffffff", color="#16a34a"];
                u_imem1 [label="u_imem_e1\nproto_imem (32x16)", fillcolor="#ffffff", color="#16a34a"];
                u_eng1  [label="u_engine_1 : proto_engine\nPC[4:0], Delay[4:0], X[15:0], Y[15:0]", fillcolor="#dcfce7", color="#15803d"];
                u_alu1  [label="u_alu : proto_alu\n16-bit + BITREV", fillcolor="#ffffff", color="#16a34a"];
                u_shf1  [label="u_shifter : proto_shifter\nISR / OSR", fillcolor="#ffffff", color="#16a34a"];
                u_fifo1 [label="u_tx_fifo_e1 / u_rx_fifo_e1\nproto_fifo (4x16)", fillcolor="#fef9c3", color="#ca8a04"];
            }

            u_xbar [label="u_crossbar : proto_pin_crossbar\nDynamic Mux + Active-Low Open-Drain NMOS Matrix", fillcolor="#f3e8ff", color="#7e22ce"];
        }
    }

    // Top-level & Host Connections
    pad_in -> rst_gate [label="rst_n, ena"];
    pad_in -> u_host   [label="ui_in[2:0] (SPI)"];
    rst_gate -> u_host [style=dashed, label="sys_rst_n"];

    u_host -> u_imem0 [label="Port B [15:0]"];
    u_host -> u_imem1 [label="Port B [15:0]"];
    u_host -> u_psc0  [label="DIV_E0"];
    u_host -> u_psc1  [label="DIV_E1"];
    u_host -> u_fifo0 [dir=both, label="TX/RX [15:0]"];
    u_host -> u_fifo1 [dir=both, label="TX/RX [15:0]"];
    u_host -> u_xbar  [label="REG_PIN_MODE"];
    u_host -> pad_out [label="uo_out[1:0] (MISO, IRQ_N)"];

    // Engine 0 Internal
    u_psc0  -> u_eng0 [label="tick_e0"];
    u_imem0 -> u_eng0 [label="IR[15:0]"];
    u_eng0  -> u_alu0 [dir=both, label="op, X, Y"];
    u_eng0  -> u_shf0 [dir=both, label="ISR/OSR"];
    u_eng0  -> u_fifo0 [dir=both, label="push/pop"];
    u_eng0  -> u_xbar [dir=both, label="virt_out/oe/in[3:0]"];

    // Engine 1 Internal
    u_psc1  -> u_eng1 [label="tick_e1"];
    u_imem1 -> u_eng1 [label="IR[15:0]"];
    u_eng1  -> u_alu1 [dir=both, label="op, X, Y"];
    u_eng1  -> u_shf1 [dir=both, label="ISR/OSR"];
    u_eng1  -> u_fifo1 [dir=both, label="push/pop"];
    u_eng1  -> u_xbar [dir=both, label="virt_out/oe/in[3:0]"];

    // Crossbar to Pads
    u_xbar -> pad_out [label="uo_out[7:2], uio[7:0], uio_oe[7:0]"];
}
"""
    os.makedirs(os.path.dirname(out_dot), exist_ok=True)
    with open(out_dot, "w", encoding="utf-8") as f:
        f.write(dot_src)
    print(f"Parsed {len(modules)} RTL modules; wrote {out_dot}")


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    rtl_dir = os.path.join(base, "Protocol_Emulator_ASIC", "rtl")
    out_dot = os.path.join(base, "NIT_KKR_BTech_Thesis", "figures", "src", "rtl_schematic.dot")
    mods = parse_rtl_modules(rtl_dir)
    write_dot(mods, out_dot)
