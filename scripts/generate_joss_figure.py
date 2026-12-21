#!/usr/bin/env python3
"""Generate the multi-panel figure for the JOSS paper.

Produces a single vector figure with three panels arranged as two in the top
row and one spanning the bottom row:

* (a) Cp, H and S for a group of high-performance gases;
* (b) mixture properties of dry air (molar and mass basis);
* (c) per-species mean Cp bias against NIST-JANAF.

Outputs ``docs/paper_JOSS/figures/figure1.pdf`` (vector) and a PNG fallback
for renderers that cannot embed PDF.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
ERROR_CSV = REPO_ROOT / 'docs' / 'audit' / 'species_error.csv'
OUT_DIR = REPO_ROOT / 'docs' / 'paper_JOSS' / 'figures'
OUT_PDF = OUT_DIR / 'figure1.pdf'
OUT_PNG = OUT_DIR / 'figure1.png'

GASES = ('H2', 'O2', 'N2', 'CO2')
TEMPS = list(range(300, 3001, 50))
GAS_COLORS = {'H2': '#c0392b', 'O2': '#2980b9', 'N2': '#27ae60', 'CO2': '#8e44ad'}


def read_bias() -> list[tuple[str, float]]:
    with open(ERROR_CSV, newline='', encoding='utf-8') as f:
        return [(row['species'], float(row['cp_rel_bias_pct'])) for row in csv.DictReader(f)]


def main() -> int:
    sys.path.insert(0, str(REPO_ROOT / 'src'))
    from pyglenn import Mixture, ThermochemicalCalculator

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with ThermochemicalCalculator() as calc:
        ids = {g: calc.get_available_species(g, exact_match=True)[0].id for g in GASES}
        props = {g: [calc.calculate_properties(i, T) for T in TEMPS] for g, i in ids.items()}
        air = Mixture(((ids['N2'], 0.79), (ids['O2'], 0.21)))
        mix = [calc.mixture_properties(air, T) for T in TEMPS]

    fig = plt.figure(figsize=(9.4, 6.4), constrained_layout=True)
    gs = fig.add_gridspec(2, 2)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, :])

    # Panel (a): Cp (solid) and S (dotted) on the left axis, H (dashed) on the
    # right axis, one colour per gas.
    ax_h = ax_a.twinx()
    gas_handles = []
    for g in GASES:
        cp = [p.cp for p in props[g]]
        s = [p.s for p in props[g]]
        h = [p.h_relative / 1000.0 for p in props[g]]
        (handle,) = ax_a.plot(TEMPS, cp, color=GAS_COLORS[g], linewidth=1.4)
        gas_handles.append(handle)
        ax_a.plot(TEMPS, s, color=GAS_COLORS[g], linewidth=0.9, linestyle=':')
        ax_h.plot(TEMPS, h, color=GAS_COLORS[g], linewidth=0.9, linestyle='--')
    ax_a.set_xlabel('Temperature (K)')
    ax_a.set_ylabel(r'$C_p$ (solid) and $S^\circ$ (dotted)  [J/(mol·K)]')
    ax_h.set_ylabel(r'$H^\circ$ (dashed)  [kJ/mol]')
    ax_a.set_title('(a) Cp, H and S of high-performance gases')
    ax_a.legend(handles=gas_handles, labels=list(GASES), title='Gas', fontsize=8, loc='upper left')

    # Panel (b): mixture properties of dry air on both bases.
    ax_b.plot(TEMPS, [m.cp_molar for m in mix], color='#e67e22', linewidth=1.4, label='molar')
    ax_b.plot(TEMPS, [m.cp_mass for m in mix], color='#16a085', linewidth=1.4, label='mass')
    ax_b.set_xlabel('Temperature (K)')
    ax_b.set_ylabel(r'$C_p$  [J/(mol·K) or J/(kg·K)]')
    ax_b.set_title('(b) Dry air mixture')
    ax_b.legend(fontsize=8)

    # Panel (c): per-species mean Cp bias against NIST-JANAF.
    rows = read_bias()
    rows.sort(key=lambda pair: pair[1])
    names = [name for name, _ in rows]
    biases = [bias for _, bias in rows]
    bar_colors = ['#c0392b' if b > 2.0 else ('#2980b9' if b < -2.0 else '#27ae60') for b in biases]
    ax_c.barh(names, biases, color=bar_colors)
    ax_c.axvline(0.0, color='black', linewidth=0.8)
    ax_c.set_xlabel('Mean relative Cp bias (%)')
    ax_c.set_title('(c) Per-species uncertainty vs NIST-JANAF')

    fig.savefig(OUT_PDF, format='pdf')
    fig.savefig(OUT_PNG, dpi=300)
    plt.close(fig)
    print(f'figure written to {OUT_PDF}')
    print(f'figure written to {OUT_PNG}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
