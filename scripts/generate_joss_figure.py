"""Generate the JOSS figure from the local 0.6.0 catalog and refit pilot."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pyglenn
from pyglenn import Mixture, ThermochemicalCalculator
from pyglenn.fitting import _properties, _refit_intervals, _sample_piece

LIMITS = ((0.01, 1e-3), (10., 1e-3), (0.01, 1e-4))


def main():
    print(pyglenn.__file__, pyglenn.__version__)
    if pyglenn.__version__ != "0.6.0":
        raise RuntimeError("Revalidate the pilot before changing versions")
    out = ROOT / "docs/paper_JOSS/figures"
    out.mkdir(exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(9, 2.95), layout="constrained")
    navy, teal, rust = "#183451", "#007975", "#B44720"
    with ThermochemicalCalculator() as calc:
        def sid(name):
            row, = calc.get_available_species(name, exact_match=True)
            return row.id

        n2, o2, ch4 = map(sid, ("N2", "O2", "CH4"))
        grid = (300., 6000.)
        mix = Mixture(((n2, .79), (o2, .21)))
        exact = calc._exact_mixture(mix, grid)
        fit, = _refit_intervals(exact, grid, calc.r_ref)
        a, b, c = axes
        for part, color in zip(calc._exact_mixture(Mixture(((n2, 1.),)), grid),
                               (teal, navy), strict=True):
            t = np.linspace(part.temp_min, part.temp_max, 250)
            a.plot(t, [_properties(part.coefficients, x, calc.r_ref)[0] for x in t],
                   color=color, lw=2.5)
        a.axvline(1000, color="0.45", ls=":")
        a.text(1200, 29.4, "1000 K", fontsize=9)
        for part in exact:
            rows = _sample_piece(part.coefficients, fit.coefficients, part.temp_min,
                                 part.temp_max, calc.r_ref, LIMITS)
            t, ratio = zip(*[(x, abs(err[0]) / (.01 + .001 * abs(q[0])))
                             for x, q, err in rows])
            b.plot(t, ratio, color=rust, lw=1.6)
        b.axhline(1, ls="--", color=navy)
        b.set_ylim(bottom=0)
        t = np.linspace(*grid, 571)
        delta = [calc.discrepancy(ch4, x).delta_cp for x in t]
        print("Methane at 6000 K:", delta[-1])
        c.axhline(0, color="0.45", lw=.8)
        c.plot(t, delta, color=teal, lw=2.5)
        a.set_ylabel("Cp  [J/(mol K)]")
        b.set_ylabel("Absolute Cp error / tolerance")
        c.set_ylabel("Cp difference  [J/(mol K)]")
        for ax, label in zip(axes, ("(a)  N₂ intervals", "(b)  N₂ / O₂ refit",
                                    "(c)  CH₄ catalogs"), strict=True):
            ax.set_title(label, loc="left", color=navy, weight="bold")
            ax.set_xlabel("Temperature [K]")
            ax.set_xticks([300, 2000, 4000, 6000])
            ax.set_xlim(150, 6150)
            ax.spines[["right", "top"]].set_visible(False)
            ax.grid(axis="y", alpha=.2)
        for ext in ("pdf", "png"):
            fig.savefig(out / f"figure1.{ext}", dpi=320,
                        metadata={"Creator": f"pyglenn {pyglenn.__version__}"})
        plt.close(fig)


if __name__ == "__main__":
    main()
