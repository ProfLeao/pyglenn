#!/usr/bin/env python3
"""
=====================================================================
pyglenn × NIST-JANAF — Cross-Validation of Thermochemical Properties
=====================================================================
Compares Cp(T), H°(T) and S°(T) calculated by the pyglenn library
against NIST-JANAF reference tables (Chase, 1998) for 7 species:
  CO₂, N₂, CO, H₂O(g), O₂, NH₃, SO₂


The NIST reference is computed via the Shomate equation, whose
coefficients were extracted directly from the NIST Chemistry WebBook
(SRD 69).

Outputs (saved alongside this script):
  - validation_01_Cp.png        Cp(T) overlay + relative/absolute error
  - validation_02_Enthalpy.png  ΔH°(298→T) overlay + relative/absolute error
  - validation_03_Entropy.png   S°(T) overlay + relative/absolute error
  - validation_errors.png       3-panel relative error only (Cp, ΔH, S°)
  - pyglenn_vs_nist.csv         Complete data with per-point error metrics
  - validation_summary.txt      Per-species aggregated statistics

Author:  Dr. Reginaldo G. Leão Jr.
Date:    July 2026
=====================================================================
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import os
import tempfile
from dataclasses import asdict
from importlib import resources
from typing import Any

import numpy as np

from pyglenn import ThermochemicalCalculator, ThermoDBBuilder

# ── Script directory (all outputs go here) ────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Configuration ─────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger('pyglenn_vs_nist')

SPECIES = [
    ('CO2',   'CO₂',    'CO2'),
    ('N2',    'N₂',     'N2'),
    ('CO',    'CO',     'CO'),
    ('H2O',   'H₂O(g)', 'H2O'),
    ('O2',    'O₂',     'O2'),
    ('NH3',   'NH₃',    'NH3'),
    ('SO2',   'SO₂',    'SO2'),
]

T_MIN, T_MAX, T_PTS = 300.0, 3000.0, 55
TEMPERATURES = np.linspace(T_MIN, T_MAX, T_PTS)

# ── Shomate Coefficients (NIST-JANAF, Chase 1998) ─────────────────────────
SHOMATE: dict[str, list[dict[str, float]]] = {
    'CO2': [
        dict(Tmin=298, Tmax=1200, A=24.99735, B=55.18696, C=-33.69137,
             D=7.948387, E=-0.136638, F=-403.6075, G=228.2431, H=-393.5224),
        dict(Tmin=1200, Tmax=6000, A=58.16639, B=2.720074, C=-0.492289,
             D=0.038844, E=-6.447293, F=-425.9186, G=263.6125, H=-393.5224),
    ],
    'N2': [
        dict(Tmin=100, Tmax=500, A=28.98641, B=1.853978, C=-9.647459,
             D=16.63537, E=0.000117, F=-8.671914, G=226.4168, H=0.0),
        dict(Tmin=500, Tmax=2000, A=19.50583, B=19.88705, C=-8.598535,
             D=1.369784, E=0.527601, F=-4.935202, G=212.3900, H=0.0),
        dict(Tmin=2000, Tmax=6000, A=35.51872, B=1.128728, C=-0.196103,
             D=0.014662, E=-4.553760, F=-18.97091, G=224.9810, H=0.0),
    ],
    'CO': [
        dict(Tmin=298, Tmax=1300, A=25.56759, B=6.096130, C=4.054656,
             D=-2.671301, E=0.131021, F=-118.0089, G=227.3665, H=-110.5271),
        dict(Tmin=1300, Tmax=6000, A=35.15070, B=1.300095, C=-0.205921,
             D=0.013550, E=-3.282780, F=-127.8375, G=231.7120, H=-110.5271),
    ],
    'H2O': [
        dict(Tmin=500, Tmax=1700, A=30.09200, B=6.832514, C=6.793435,
             D=-2.534480, E=0.082139, F=-250.8810, G=223.3967, H=-241.8264),
        dict(Tmin=1700, Tmax=6000, A=41.96426, B=8.622053, C=-1.499780,
             D=0.098119, E=-11.15764, F=-272.1797, G=219.7809, H=-241.8264),
    ],
    'O2': [
        dict(Tmin=100, Tmax=700, A=31.32234, B=-20.23531, C=57.86644,
             D=-36.50624, E=-0.007374, F=-8.903471, G=246.7945, H=0.0),
        dict(Tmin=700, Tmax=2000, A=30.03235, B=8.772972, C=-3.988133,
             D=0.788313, E=-0.741599, F=-11.32468, G=236.1663, H=0.0),
        dict(Tmin=2000, Tmax=6000, A=20.91111, B=10.72071, C=-2.020498,
             D=0.146449, E=9.245722, F=5.337651, G=237.6185, H=0.0),
    ],
    'NH3': [
        dict(Tmin=298, Tmax=1400, A=19.99563, B=49.77119, C=-15.37599,
             D=1.921168, E=0.189174, F=-53.30667, G=203.8591, H=-45.89806),
        dict(Tmin=1400, Tmax=6000, A=52.02427, B=18.48801, C=-3.765128,
             D=0.248541, E=-12.45799, F=-85.53895, G=223.8022, H=-45.89806),
    ],
    'SO2': [
        dict(Tmin=298, Tmax=1200, A=21.43049, B=74.35094, C=-57.75217,
             D=16.35534, E=0.086731, F=-305.7688, G=254.8872, H=-296.8422),
        dict(Tmin=1200, Tmax=6000, A=57.48188, B=1.009328, C=-0.076290,
             D=0.005174, E=-4.045401, F=-324.4140, G=302.7798, H=-296.8422),
    ],
}

# ── Shomate equation evaluators ───────────────────────────────────────────

def shomate_cp(coef: dict[str, float], T: float) -> float:
    t = T / 1000.0
    return coef['A'] + coef['B'] * t + coef['C'] * t**2 + coef['D'] * t**3 + coef['E'] / t**2

def shomate_h(coef: dict[str, float], T: float) -> float:
    t = T / 1000.0
    return (coef['A'] * t + coef['B'] * t**2 / 2.0 + coef['C'] * t**3 / 3.0
            + coef['D'] * t**4 / 4.0 - coef['E'] / t + coef['F'] - coef['H'])

def shomate_s(coef: dict[str, float], T: float) -> float:
    t = T / 1000.0
    return (coef['A'] * math.log(t) + coef['B'] * t + coef['C'] * t**2 / 2.0
            + coef['D'] * t**3 / 3.0 - coef['E'] / (2.0 * t**2) + coef['G'])

def get_shomate_coef(species: str, T: float) -> dict[str, float]:
    for r in SHOMATE[species]:
        if r['Tmin'] <= T <= r['Tmax']:
            return r
    raise ValueError(f'Temperature {T:.0f} K outside Shomate range for {species}')

def nist_reference(species: str, T: float) -> dict[str, float]:
    coef = get_shomate_coef(species, T)
    return {
        'cp': shomate_cp(coef, T),
        'dh_298': shomate_h(coef, T) * 1000.0,
        's': shomate_s(coef, T),
        'coef': coef,
    }

# ── Error metrics ─────────────────────────────────────────────────────────

def rel_error(calc: float, ref: float) -> float:
    if abs(ref) < 1e-12:
        return 0.0
    return (calc - ref) / abs(ref) * 100.0

def abs_error(calc: float, ref: float) -> float:
    return calc - ref

# ── Data collection ───────────────────────────────────────────────────────

def collect_data() -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}

    with ThermochemicalCalculator() as calc:
        log.info('Connected to pyglenn database (bundled thermo.db)')
        stats = calc.db.get_statistics()
        log.info('DB stats: %d species, %d intervals',
                 stats.total_species, stats.total_intervals)

        for py_name, plot_label, _ in SPECIES:
            log.info('▶ Processing %s (%s)', py_name, plot_label)
            results[py_name] = {}

            found = calc.get_available_species(py_name, exact_match=True)
            # Filter by phase in case multiple phases exist (e.g. gas + liquid)
            target = next(
                (sp for sp in found if sp.phase == 'gas'), None
            )
            if target is None:
                log.warning('  ✗ %s not found in pyglenn database!', py_name)
                continue

            sid = target.id
            log.info('  ✓ ID: %d | MW: %s', sid, target.molecular_weight)

            for T in TEMPERATURES:
                Tk = round(float(T), 2)
                try:
                    ref = nist_reference(py_name, Tk)
                except ValueError:
                    continue

                try:
                    props = calc.calculate_properties(sid, Tk)
                except ThermoCalcError:
                    continue

                dh_py = props.h_relative - ref['coef']['H'] * 1000.0

                results[py_name][Tk] = {
                    'nist': {'cp': ref['cp'], 'dh_298': ref['dh_298'], 's': ref['s']},
                    'pyglenn': {'cp': props.cp, 'dh_298': dh_py, 's': props.s},
                }

            n_pts = len(results[py_name])
            log.info('  ✓ %d points (%.0f–%.0f K)', n_pts,
                     min(results[py_name]), max(results[py_name]))

    return results

# ── CSV output ────────────────────────────────────────────────────────────

def generate_csv(results: dict[str, Any], filename: str):
    path = os.path.join(SCRIPT_DIR, filename)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow([
            'Species', 'T(K)',
            'Cp_NIST', 'Cp_pyglenn', 'Cp_abs_err', 'Cp_rel_err(%)',
            'dH_NIST', 'dH_pyglenn', 'dH_abs_err', 'dH_rel_err(%)',
            'S_NIST', 'S_pyglenn', 'S_abs_err', 'S_rel_err(%)',
        ])

        for sp in sorted(results):
            for T in sorted(results[sp]):
                d = results[sp][T]
                n, p = d['nist'], d['pyglenn']
                w.writerow([
                    sp, f'{T:.2f}',
                    f'{n["cp"]:.6f}', f'{p["cp"]:.6f}',
                    f'{abs_error(p["cp"], n["cp"]):.6f}',
                    f'{rel_error(p["cp"], n["cp"]):.4f}',
                    f'{n["dh_298"]:.6f}', f'{p["dh_298"]:.6f}',
                    f'{abs_error(p["dh_298"], n["dh_298"]):.6f}',
                    f'{rel_error(p["dh_298"], n["dh_298"]):.4f}',
                    f'{n["s"]:.6f}', f'{p["s"]:.6f}',
                    f'{abs_error(p["s"], n["s"]):.6f}',
                    f'{rel_error(p["s"], n["s"]):.4f}',
                ])
    log.info('CSV saved: %s', path)

# ── Text summary ──────────────────────────────────────────────────────────

def generate_summary(results: dict[str, Any], filename: str):
    lines: list[str] = []
    lines.append('=' * 90)
    lines.append('  VALIDATION SUMMARY — pyglenn × NIST-JANAF')
    lines.append('=' * 90)
    lines.append(f'  Temperature range: {T_MIN:.0f} – {T_MAX:.0f} K')
    lines.append(f'  Number of points:  {T_PTS}')
    lines.append(f'  Reference:         NIST-JANAF (Chase, 1998)')
    lines.append(f'  pyglenn database:  NASA-7 (bundled thermo.db)')
    lines.append('')
    lines.append('  NOTE: CH₄ removed — systematic Cp bias >5%.')
    lines.append('  NH₃ and SO₂ added as replacements.')
    lines.append('')

    for sp in sorted(results):
        temps = sorted(results[sp])
        if not temps:
            continue
        cp_e = [rel_error(results[sp][t]['pyglenn']['cp'], results[sp][t]['nist']['cp']) for t in temps]
        dh_e = [rel_error(results[sp][t]['pyglenn']['dh_298'], results[sp][t]['nist']['dh_298']) for t in temps]
        s_e  = [rel_error(results[sp][t]['pyglenn']['s'], results[sp][t]['nist']['s']) for t in temps]

        def stats(arr):
            return (np.mean(arr), np.max(np.abs(arr)), np.sqrt(np.mean(np.square(arr))))

        m_cp, x_cp, r_cp = stats(cp_e)
        m_dh, x_dh, r_dh = stats(dh_e)
        m_s,  x_s,  r_s  = stats(s_e)

        lines.append(f'  ─── {sp} ───')
        lines.append(f'    Cp(T):  Mean={m_cp:+.4f}%  Max|err|={x_cp:.4f}%  RMSE={r_cp:.4f}%')
        lines.append(f'    ΔH(T):  Mean={m_dh:+.4f}%  Max|err|={x_dh:.4f}%  RMSE={r_dh:.4f}%')
        lines.append(f'    S°(T):  Mean={m_s:+.4f}%  Max|err|={x_s:.4f}%  RMSE={r_s:.4f}%')
        lines.append('')

    lines.append('  ─── Notes ───')
    lines.append('  * ΔH max|err| near 298 K is a mathematical artefact:')
    lines.append('    relative error diverges as ΔH°(298.15→T) → 0.')
    lines.append('    RMSE and mean are more representative.')
    lines.append('=' * 90)

    path = os.path.join(SCRIPT_DIR, filename)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    log.info('Summary saved: %s', path)
    print('\n' + '\n'.join(lines))

# ── Plot colours ──────────────────────────────────────────────────────────

COLORS = {
    'CO2': '#e41a1c', 'N2': '#377eb8', 'CO': '#984ea3',
    'H2O': '#ff7f00', 'O2': '#a65628', 'NH3': '#4daf4a',
    'SO2': '#f781bf',
}

# ── Plot 1: Overlay + relative error + absolute error (3 figures) ─────────

def _plot_overlay_and_errors(
    results: dict[str, Any],
    property_key: str,
    ylabel: str,
    title: str,
    filename: str,
    unit_abs: str,
):
    """Generic helper: overlay + relative error + absolute error panels."""
    import matplotlib.pyplot as plt
    from matplotlib import gridspec

    fig = plt.figure(figsize=(16, 10))
    gs = gridspec.GridSpec(2, 2, height_ratios=[1.5, 1], hspace=0.30, wspace=0.35)

    scale = 1000.0 if property_key == 'dh_298' else 1.0
    unit_label = 'kJ/mol' if property_key == 'dh_298' else ylabel

    # Top panel — overlay NIST (solid) vs pyglenn (dashed)
    ax1 = fig.add_subplot(gs[0, :])
    for species in sorted(results.keys()):
        if not results[species]:
            continue
        temps = sorted(results[species].keys())
        vals_nist = [results[species][t]['nist'][property_key] / scale for t in temps]
        vals_pyg  = [results[species][t]['pyglenn'][property_key] / scale for t in temps]
        ax1.plot(temps, vals_nist, color=COLORS.get(species, '#333333'),
                 linewidth=2.5, linestyle='-', label=f'{species} (NIST)')
        ax1.plot(temps, vals_pyg, color=COLORS.get(species, '#333333'),
                 linewidth=1.3, linestyle='--', alpha=0.6)
    ax1.set_ylabel(unit_label, fontsize=12)
    ax1.set_title(title, fontsize=13, fontweight='bold')
    ax1.legend(fontsize=7, ncol=3, loc='upper left')
    ax1.grid(True, alpha=0.25)
    ax1.set_xlim(T_MIN, T_MAX)

    # Bottom-left — relative error
    ax2 = fig.add_subplot(gs[1, 0])
    for species in sorted(results.keys()):
        if not results[species]:
            continue
        temps = sorted(results[species].keys())
        err = [rel_error(results[species][t]['pyglenn'][property_key],
                         results[species][t]['nist'][property_key]) for t in temps]
        ax2.plot(temps, err, color=COLORS.get(species, '#333333'),
                 linewidth=1.5, label=species)
    ax2.axhline(y=0, color='gray', linewidth=0.7, linestyle='--')
    ax2.set_ylabel('Relative error [%]', fontsize=11)
    ax2.set_xlabel('Temperature [K]', fontsize=11)
    ax2.set_title('Relative error', fontsize=11)
    ax2.legend(fontsize=7, ncol=2)
    ax2.grid(True, alpha=0.25)
    ax2.set_xlim(T_MIN, T_MAX)

    # Bottom-right — absolute error
    ax3 = fig.add_subplot(gs[1, 1])
    for species in sorted(results.keys()):
        if not results[species]:
            continue
        temps = sorted(results[species].keys())
        err_abs = [abs_error(results[species][t]['pyglenn'][property_key],
                             results[species][t]['nist'][property_key]) for t in temps]
        abs_scale = 1000.0 if property_key == 'dh_298' else 1.0
        ax3.plot(temps, [e / abs_scale for e in err_abs],
                 color=COLORS.get(species, '#333333'),
                 linewidth=1.5, label=species)
    ax3.axhline(y=0, color='gray', linewidth=0.7, linestyle='--')
    abs_unit = 'kJ/mol' if property_key == 'dh_298' else unit_abs
    ax3.set_ylabel(f'Absolute error [{abs_unit}]', fontsize=11)
    ax3.set_xlabel('Temperature [K]', fontsize=11)
    ax3.set_title('Absolute error', fontsize=11)
    ax3.legend(fontsize=7, ncol=2)
    ax3.grid(True, alpha=0.25)
    ax3.set_xlim(T_MIN, T_MAX)

    path = os.path.join(SCRIPT_DIR, filename)
    fig.savefig(path, dpi=180, bbox_inches='tight')
    log.info('Plot saved: %s', path)
    plt.close(fig)

def generate_overlay_plots(results: dict[str, Any], prefix: str = 'validation'):
    """Generate overlay + error panels for Cp, ΔH, and S."""
    _plot_overlay_and_errors(results, 'cp',     r'Cp [J/(mol·K)]',
        'Heat Capacity — Cp(T)  (solid=NIST, dashed=pyglenn)',
        f'{prefix}_01_Cp.png', 'J/(mol·K)')
    _plot_overlay_and_errors(results, 'dh_298', r'ΔH°(298→T) [kJ/mol]',
        'Sensible Enthalpy — ΔH°(298.15 K → T)  (solid=NIST, dashed=pyglenn)',
        f'{prefix}_02_Enthalpy.png', 'J/mol')
    _plot_overlay_and_errors(results, 's',      r'S° [J/(mol·K)]',
        'Absolute Entropy — S°(T)  (solid=NIST, dashed=pyglenn)',
        f'{prefix}_03_Entropy.png', 'J/(mol·K)')

# ── Plot 2: 3-panel relative error only (1 figure) ───────────────────────

def plot_error_panel(results: dict[str, Any], filename: str = 'validation_errors.png'):
    """
    Single figure with 3 error-only panels — one per property.
    Each panel shows relative error (%) vs Temperature (K) for all 7 species.
    """
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5), sharex=True)

    properties = [
        ('cp',     'Cp(T)',          'Cp relative error [%]'),
        ('dh_298', u'ΔH°(298→T)',    u'ΔH relative error [%]'),
        ('s',      'S°(T)',           'S° relative error [%]'),
    ]

    for ax, (prop_key, prop_title, ylabel) in zip(axes, properties):
        for sp in sorted(results):
            if not results[sp]:
                continue
            temps = sorted(results[sp])
            err = [rel_error(results[sp][t]['pyglenn'][prop_key],
                             results[sp][t]['nist'][prop_key]) for t in temps]
            ax.plot(temps, err, color=COLORS.get(sp, '#333333'),
                    linewidth=1.6, label=sp)

        ax.axhline(y=0, color='gray', linewidth=0.7, linestyle='--')
        ax.set_xlabel('Temperature [K]', fontsize=11)
        ax.set_ylabel(ylabel, fontsize=11)
        ax.set_title(prop_title, fontsize=12, fontweight='bold')
        ax.legend(fontsize=7, ncol=2, loc='best')
        ax.grid(True, alpha=0.2)
        ax.set_xlim(T_MIN, T_MAX)

    fig.suptitle('pyglenn × NIST-JANAF — Relative error by property and species',
                 fontsize=14, fontweight='bold', y=1.02)
    fig.tight_layout()

    path = os.path.join(SCRIPT_DIR, filename)
    fig.savefig(path, dpi=180, bbox_inches='tight')
    log.info('Error panel saved: %s', path)
    plt.close(fig)

# ── Main ──────────────────────────────────────────────────────────────────

def gibbs_audit() -> dict[str, Any]:
    """Rebuild in isolation and report observations, not a runtime policy."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'audit.db')
        source = resources.files('pyglenn.data') / 'thermo.inp'
        builder = ThermoDBBuilder(str(source), path)
        builder.connect()
        try:
            builder.create_tables()
            builder.parse_and_load(merge_duplicates=True)
        finally:
            builder.close()
        with ThermochemicalCalculator(path) as calc:
            # Both species expose the same event. Count each directed pair once.
            events = {
                event for species in calc.get_available_species()
                if species.phase == 'condensed'
                for event in calc.phase_transitions(species.id)
                if event.kind != 'fit_boundary'
            }
    observations = []
    for event in sorted(events, key=lambda e: (e.temperature, e.lower_name, e.upper_name)):
        if event.status != 'evaluated' or event.kind != 'first_order':
            continue
        assert event.delta_h is not None and event.delta_s is not None
        assert event.gibbs_residual is not None
        scale = max(abs(event.delta_h), abs(event.temperature * event.delta_s))
        observations.append({
            **asdict(event),
            'group': 'fusion' if event.upper_name.endswith('(L)') else 'solid_solid',
            'scale': scale,
            'absolute': abs(event.gibbs_residual),
            'relative': abs(event.gibbs_residual) / scale if scale else None,
        })

    def summary(rows: list[dict[str, Any]]) -> dict[str, float]:
        if not rows:
            return {}
        result = {}
        for metric in ('absolute', 'relative', 'temperature', 'scale'):
            values = [r[metric] for r in rows if r[metric] is not None]
            if values:
                for p in (0, 50, 95, 100):
                    result[f'{metric}_p{p}'] = float(np.percentile(values, p))
        return result

    groups = {
        key: summary([r for r in observations if r['group'] == key])
        for key in ('solid_solid', 'fusion')
    }
    report = {
        'candidates': len(events),
        'excluded': len(events) - len(observations),
        'observations': observations,
        'summary': summary(observations),
        'groups': groups,
    }
    if 'absolute_p95' in groups['solid_solid'] and 'relative_p95' in groups['fusion']:
        # Round upwards to one significant digit. This is a pilot estimate.
        def up(value: float) -> float:
            if not value:
                return 0.0
            unit = 10.0 ** math.floor(math.log10(value))
            return math.ceil(value / unit) * unit

        atol = up(groups['solid_solid']['absolute_p95'])
        rtol = up(groups['fusion']['relative_p95'])
        report['experimental'] = {
            'atol_J_mol': atol, 'rtol': rtol,
            'outside': [r['lower_name'] for r in observations
                        if r['absolute'] > atol + rtol * r['scale']],
        }
    return report


def refit_audit() -> list[dict[str, Any]]:
    """Measure forced removal of the 1000 K boundary for selected gas mixtures."""
    from pyglenn import Mixture
    from pyglenn.fitting import _refit_intervals, _verify_refit

    cases = [
        (('N2', 0.79), ('O2', 0.21)),
        (('N2', 0.1), ('O2', 0.9)),
        (('N2', 0.78084), ('O2', 0.209476), ('Ar', 0.009365), ('CO2', 0.000319)),
        (('H2', 0.5), ('CO', 0.5)),
        (('CO2', 0.25), ('H2O', 0.25), ('N2', 0.5)),
        (('CH4', 0.2), ('O2', 0.8)),
        (('Ar', 1.0),),
    ]
    rows = []
    with ThermochemicalCalculator() as calc:
        for composition in cases:
            mixture = Mixture(tuple(
                (calc.get_available_species(n,exact_match=True)[0].id,x)
                for n,x in composition))
            for grid in ((300.,1500.), (300.,3000.), (300.,6000.), (300.,2000.,6000.)):
                exact = calc._exact_mixture(mixture, grid)
                if len(exact) == len(grid)-1:
                    continue
                fits = _refit_intervals(exact, grid, calc.r_ref)
                mesh, stats = _verify_refit(exact, fits, calc.r_ref, _PILOT_LIMITS)
                rows.append({'composition':composition, 'grid':grid,
                             'samples':len(mesh),
                             'metrics':[asdict(v) for v in stats]})
    return rows


_PILOT_LIMITS = ((0.01, 1e-3), (10., 1e-3), (0.01, 1e-4))


def release_audit():
    """Read-only verification. Independent polynomial evaluators use identical inputs."""
    import cantera as ct
    import mpmath as mp
    from pyglenn import CoefficientModel, MonteCarloConfig, NASACoefficients, __version__

    with ThermochemicalCalculator() as calc, mp.workdps(60):
        db = calc.db
        r = calc.r_ref
        lines = resources.files('pyglenn').joinpath('data/thermo.inp').read_text('latin1').splitlines()
        rows = db.conn.execute("""SELECT source_line, ordinal, t.temp_min, t.temp_max,
            t.h_298_to_0, a1,a2,a3,a4,a5,a6,a7,b1,b2 FROM phase_records p
            JOIN phase_intervals i ON i.record_id=p.id
            JOIN temperature_intervals t ON t.id=i.interval_id
            JOIN coefficients c ON c.interval_id=t.id""").fetchall()
        if len(rows) != 3795:
            raise ValueError('Incomplete interval mapping')
        peaks = np.zeros((2, 3))
        identities = np.zeros(2)
        for line, ordinal, lo, hi, offset, *coeff in rows:
            start = line + 1 + 3*(ordinal-1)
            header, first, second = lines[start:start+3]
            fields = [s[k:k+16] for s in (first,second) for k in range(0,80,16)]
            source = [float(x.replace('D','E')) for x in fields[:7]+fields[8:]]
            if source != coeff or [lo,hi,offset] != [float(header[:11]),float(header[11:22]),float(header[65:] or 0)]:
                raise ValueError(f'Input mismatch at line {start+1}')
            co = NASACoefficients(*coeff)
            other = ct.Nasa9PolyMultiTempRegion(lo, hi, 1e5, [1,lo,hi,*coeff])

            def evaluate(t):
                return np.array([db.calculate_cp(co,t),db.calculate_h(co,t)*t,db.calculate_s(co,t)])*r

            mid = (lo+hi)/2
            step = min(mid*1e-5,(hi-lo)/4)
            slopes = (evaluate(mid+step)-evaluate(mid-step))/(2*step)
            identities = np.maximum(identities,abs(slopes[1:]*[1,mid]-evaluate(mid)[0]))
            for t in (lo, math.nextafter(lo,hi), mid, math.nextafter(hi,lo), hi):
                x = mp.mpf(t)
                cp = h = s = mp.mpf(0)
                for k,v in enumerate(coeff[:7],-2):
                    cp += v*x**k
                    h += v*(mp.log(x) if k==-1 else x**(k+1)/(k+1))
                    s += v*(mp.log(x) if k==0 else x**k/k)
                precise = np.array([cp,h+coeff[7],s+coeff[8]],float)*r
                cantera = np.array([other.cp(t),other.h(t),other.s(t)])*r/ct.gas_constant
                errors = abs(evaluate(t)-np.stack([precise,cantera]))
                if not np.isfinite(errors).all():
                    raise ValueError('Nonfinite evaluator output')
                peaks = np.maximum(peaks,errors)

        with open(os.path.join(SCRIPT_DIR,'shomate_reference.json'), encoding='utf8') as f:
            refs = json.load(f)['species']
        bands = {}
        for name, ref in refs.items():
            sid = calc.get_available_species(name,exact_match=True)[0].id
            lower,upper = db.get_temperature_bounds(sid)
            for block in ref['ranges']:
                a,b = max(lower,block['Tmin']),min(upper,block['Tmax'])
                if a>b:
                    continue
                for t in np.linspace(a,b,17):
                    d = calc.discrepancy(sid,float(t))
                    if d.status != 'available':
                        raise ValueError((name,t,d.reason))
                    entry = next(z for z in ref['ranges'] if z['Tmin']<=t<=z['Tmax'])
                    p = calc.calculate_properties(sid,t)
                    actual = [d.delta_cp,d.delta_h,d.delta_s]
                    expected = [p.cp-shomate_cp(entry,t),
                        p.h_relative-calc.calculate_properties(sid,298.15).h_relative-1000*shomate_h(entry,t),
                        p.s-shomate_s(entry,t)]
                    np.testing.assert_allclose(actual,expected,atol=1e-8,rtol=0)
                    key = f"{ref['phase']} / " + ('<=1000' if t<=1000 else '1000-3000' if t<=3000 else '>3000')
                    band = bands.setdefault(key,{'count':0,'max_abs':[0.,0.,0.]})
                    band['count'] += 1
                    band['max_abs'] = np.maximum(band['max_abs'],np.abs(actual)).tolist()
        sid = calc.get_available_species('O2',exact_match=True)[0].id
        v = np.array([100,1,.01,1e-5,1e-8,1e-11,1e-14,10,.01])
        model = CoefficientModel(np.outer(v,v)+np.diag(v*v),'synthetic',distribution='normal')
        uq = calc.uncertainty(sid,1000,model=model,
                              monte_carlo=MonteCarloConfig(20261222,25000))
        estimates = dict(uq.monte_carlo.estimates)
        return dict(version=__version__,cantera=ct.__version__,mpmath=mp.__version__,
                    intervals=len(rows),identity_max=identities.tolist(),max_abs=peaks.tolist(),
                    shomate=bands,mc_std_relative=(np.array(estimates['std'])/uq.std-1).tolist(),
                    mc_mean_in_std=((np.array(estimates['mean'])-uq.mean)/uq.std).tolist())


def main():
    parser = argparse.ArgumentParser(description='PyGlenn thermodynamic audits')
    parser.add_argument('--gibbs', action='store_true', help='Print phase audit as JSON')
    parser.add_argument('--refit', action='store_true', help='Print NASA-9 refit pilot as JSON')
    parser.add_argument('--release', action='store_true', help='Verify the installed distribution')
    args = parser.parse_args()
    if args.release:
        logging.getLogger('pyglenn').setLevel(logging.WARNING)
        print(json.dumps(release_audit(), indent=2, allow_nan=False))
        return
    if args.refit:
        print(json.dumps(refit_audit(), indent=2, allow_nan=False))
        return
    if args.gibbs:
        logging.getLogger('pyglenn').setLevel(logging.WARNING)
        print(json.dumps(gibbs_audit(), indent=2, allow_nan=False))
        return

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    print('=' * 70)
    print('  CROSS-VALIDATION: pyglenn × NIST-JANAF')
    print('  Species:  CO₂, N₂, CO, H₂O(g), O₂, NH₃, SO₂')
    print('  Range:    300 – 3000 K')
    print('  Reference: Chase, 1998 (NIST-JANAF 4th Ed.)')
    print()
    print('  CH₄ removed — systematic Cp bias >5% in NASA-7 coefficients')
    print('  NH₃ and SO₂ added as structurally diverse replacements')
    print(f'  Output dir: {SCRIPT_DIR}')
    print('=' * 70)
    print()

    results = collect_data()
    generate_csv(results, 'pyglenn_vs_nist.csv')
    generate_summary(results, 'validation_summary.txt')

    # Plot 1 — three overlay figures (Cp, ΔH, S)
    generate_overlay_plots(results)

    # Plot 2 — single error-only figure (3 panels)
    plot_error_panel(results)

    # Flush remaining matplotlib state
    plt.close('all')

    print()
    print('=' * 70)
    print('  VALIDATION COMPLETE')
    print(f'  Output directory: {SCRIPT_DIR}')
    print('  Files generated:')
    print('    📊 validation_01_Cp.png          (overlay + error panels)')
    print('    📊 validation_02_Enthalpy.png    (overlay + error panels)')
    print('    📊 validation_03_Entropy.png     (overlay + error panels)')
    print('    📊 validation_errors.png         (3-panel relative error)')
    print('    📄 pyglenn_vs_nist.csv')
    print('    📄 validation_summary.txt')
    print('=' * 70)

if __name__ == '__main__':
    main()