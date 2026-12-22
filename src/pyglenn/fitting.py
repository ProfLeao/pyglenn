"""Least-squares fitting of NASA-9 polynomials to tabulated Cp(T) data.

This module exposes :func:`fit_nasa9` (single temperature interval) and
:func:`fit_nasa9_multi` (several intervals with continuity of Cp and its
first derivative at each internal breakpoint). Both derive the integration
constants so that the NASA-9 enthalpy convention is satisfied exactly.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import wraps
from itertools import pairwise
from typing import ParamSpec, TypeVar

import numpy as np

from .database import R_GLENN, ThermoDBQuery
from .models import IntervalData, NASACoefficients, PropertyError

__all__ = ['fit_nasa7', 'fit_nasa7_multi', 'fit_nasa9', 'fit_nasa9_multi']

# Minimum number of data points required to determine the seven a-coefficients.
_MIN_POINTS = 7


def _references(
    mode: str | None, h_ref: float | None, s_ref: float | None
) -> tuple[float, float | None]:
    if mode is None:
        warnings.warn(
            "Omitting mode is deprecated. Specify mode='relative' or 'absolute'.",
            DeprecationWarning,
            stacklevel=3,
        )
        return (0.0 if h_ref is None else h_ref), s_ref
    if mode == 'relative':
        if h_ref not in (None, 0.0) or s_ref not in (None, 0.0):
            raise ValueError('relative mode requires zero H and S at t_ref')
        return 0.0, 0.0
    if mode != 'absolute':
        raise ValueError("mode must be 'relative' or 'absolute'")
    if h_ref is None or s_ref is None:
        raise ValueError('absolute mode requires explicit h_ref and s_ref')
    return h_ref, s_ref


def fit_nasa9(
    temperatures: Sequence[float],
    cp_values: Sequence[float],
    *,
    t_ref: float = 298.15,
    mode: str | None = None,
    h_ref: float | None = None,
    s_ref: float | None = None,
    weights: Sequence[float] | None = None,
    r_ref: float = R_GLENN,
) -> NASACoefficients:
    """Fit NASA-9 coefficients ``a1..a7`` to tabulated Cp(T) data.

    Fits the seven heat-capacity coefficients by (weighted) least squares in
    the dimensionless form::

        Cp/R = a1/T² + a2/T + a3 + a4·T + a5·T² + a6·T³ + a7·T⁴

    The enthalpy integration constant ``b1`` is **not** fitted: it is derived
    so that the NASA-9 convention ``H°(t_ref) = h_ref`` holds exactly. The
    entropy constant anchors S at the same temperature. Only the legacy
    path without an entropy anchor sets b2 to zero.

    Args:
        temperatures: Temperatures in Kelvin (must be strictly positive).
        cp_values: Heat capacity at each temperature, in J/(mol·K).
        t_ref: Reference temperature in Kelvin for the enthalpy anchor
            (default 298.15).
        mode: 'relative' anchors both properties at zero. 'absolute' requires
            both references. Omitting mode preserves the deprecated legacy fit.
        h_ref: Enthalpy H° at ``t_ref`` in J/mol (absolute mode). The returned
            ``b1`` guarantees H°(t_ref) == h_ref.
        s_ref: Entropy (absolute mode) at ``t_ref`` in J/(mol·K). When given, the
            returned ``b2`` guarantees S°(t_ref) == s_ref.
        weights: Optional per-point weights (same length as ``temperatures``).
            Defaults to uniform weights.
        r_ref: Reference gas constant used to denormalize ``cp_values`` and
            ``h_ref``. Defaults to :data:`~pyglenn.R_GLENN`, the value used by
            the bundled database.

    Returns:
        :class:`~pyglenn.NASACoefficients` with ``a1..a7``, ``b1`` and ``b2``.

    Raises:
        ValueError: If the inputs are inconsistent, too short, or contain
            non-positive temperatures, non-finite values, or invalid weights.

    Notes:
        **NASA-9 convention.** The enthalpy integration constant is ``b1``;
        ``a6`` and ``a7`` multiply T³ and T⁴ in the Cp polynomial and are
        **not** integration constants. The fitted coefficients follow the same
        convention as the rest of pyglenn, so they can be evaluated directly
        with :meth:`pyglenn.ThermoDBQuery.calculate_cp`.

        **Conditioning.** The fit is performed in the scaled variable
        ``u = T / T_scale`` (with ``T_scale`` the geometric mean temperature)
        to keep the design matrix well-conditioned. Very wide temperature
        ranges remain inherently ill-conditioned; NASA datasets split each
        species into several intervals, so prefer fitting one interval at a
        time.
    """
    T = np.asarray(temperatures, dtype=float)
    cp = np.asarray(cp_values, dtype=float)

    if T.ndim != 1 or cp.ndim != 1:
        raise ValueError('temperatures and cp_values must be one-dimensional')
    if T.size != cp.size:
        raise ValueError(
            f'temperatures and cp_values must have the same length '
            f'(got {T.size} and {cp.size})'
        )
    if T.size < _MIN_POINTS:
        raise ValueError(
            f'at least {_MIN_POINTS} data points are required to fit seven '
            f'coefficients (got {T.size})'
        )
    if not np.all(np.isfinite(T)):
        raise ValueError('temperatures must be finite')
    if np.any(T <= 0.0):
        raise ValueError('temperatures must be strictly positive')
    if not np.all(np.isfinite(cp)):
        raise ValueError('cp_values must be finite')

    t_ref = float(t_ref)
    h_ref, s_ref = _references(mode, h_ref, s_ref)
    h_ref = float(h_ref)
    r_ref = float(r_ref)
    if not np.isfinite(t_ref) or t_ref <= 0.0:
        raise ValueError('t_ref must be finite and strictly positive')
    if not np.isfinite(h_ref):
        raise ValueError('h_ref must be finite')
    if not np.isfinite(r_ref) or r_ref <= 0.0:
        raise ValueError('r_ref must be finite and strictly positive')

    if s_ref is not None:
        s_ref = float(s_ref)
        if not np.isfinite(s_ref):
            raise ValueError('s_ref must be finite')

    if weights is None:
        w = np.ones(T.size, dtype=float)
    else:
        w = np.asarray(weights, dtype=float)
        if w.ndim != 1 or w.size != T.size:
            raise ValueError('weights must be one-dimensional and match temperatures')
        if not np.all(np.isfinite(w)):
            raise ValueError('weights must be finite')
        if np.any(w < 0.0):
            raise ValueError('weights must be non-negative')
        if np.all(w == 0.0):
            raise ValueError('at least one weight must be positive')

    # Denormalize Cp with the chosen reference gas constant.
    y = cp / r_ref

    # Fit in the scaled variable u = T / T_scale (u is O(1)).
    T_scale = float(np.exp(np.mean(np.log(T))))
    u = T / T_scale

    sqrt_w = np.sqrt(w)
    X = np.column_stack([u**-2, u**-1, np.ones_like(u), u, u**2, u**3, u**4])
    X = X * sqrt_w[:, None]
    y = y * sqrt_w

    c, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    if rank < _MIN_POINTS:
        raise ValueError(
            f'design matrix is rank-deficient (rank {rank} < {_MIN_POINTS}); '
            'provide at least 7 distinct temperatures'
        )

    # Map the scaled coefficients back to the standard NASA-9 basis.
    a1 = float(c[0]) * T_scale**2
    a2 = float(c[1]) * T_scale
    a3 = float(c[2])
    a4 = float(c[3]) / T_scale
    a5 = float(c[4]) / T_scale**2
    a6 = float(c[5]) / T_scale**3
    a7 = float(c[6]) / T_scale**4

    # Enthalpy integration constant: enforce H°(t_ref) = h_ref exactly.
    log_t_ref = float(np.log(t_ref))
    p_ref = (
        -a1 / t_ref**2
        + a2 * log_t_ref / t_ref
        + a3
        + a4 * t_ref / 2
        + a5 * t_ref**2 / 3
        + a6 * t_ref**3 / 4
        + a7 * t_ref**4 / 5
    )
    b1 = h_ref / r_ref - t_ref * p_ref

    # Entropy integration constant: optional anchor, otherwise 0.0.
    if s_ref is None:
        b2 = 0.0
    else:
        q_ref = (
            -a1 / (2 * t_ref**2)
            - a2 / t_ref
            + a3 * log_t_ref
            + a4 * t_ref
            + a5 * t_ref**2 / 2
            + a6 * t_ref**3 / 3
            + a7 * t_ref**4 / 4
        )
        b2 = s_ref / r_ref - q_ref

    return NASACoefficients(
        a1=a1,
        a2=a2,
        a3=a3,
        a4=a4,
        a5=a5,
        a6=a6,
        a7=a7,
        b1=b1,
        b2=b2,
    )


def _basis_matrix(u: np.ndarray) -> np.ndarray:
    """Scaled NASA-9 Cp basis ``[u^-2, u^-1, 1, u, u², u³, u⁴]`` (M×7)."""
    return np.column_stack([u**-2, u**-1, np.ones_like(u), u, u**2, u**3, u**4])


def _basis_vector(u: float) -> np.ndarray:
    """The scaled Cp basis evaluated at a scalar ``u`` (length 7)."""
    return np.array([u**-2, u**-1, 1.0, u, u**2, u**3, u**4])


def _deriv_vector(u: float) -> np.ndarray:
    """d/du of the scaled Cp basis at a scalar ``u`` (length 7)."""
    return np.array([-2.0 * u**-3, -(u**-2), 0.0, 1.0, 2.0 * u, 3.0 * u**2, 4.0 * u**3])


def _h_poly(a: Sequence[float], T: float) -> float:
    """Polynomial part of H/RT (without ``b1/T``) for a NASA-9 coefficient set."""
    a1, a2, a3, a4, a5, a6, a7 = a
    return float(
        -a1 / T**2
        + a2 * np.log(T) / T
        + a3
        + a4 * T / 2
        + a5 * T**2 / 3
        + a6 * T**3 / 4
        + a7 * T**4 / 5
    )


def _s_poly(a: Sequence[float], T: float) -> float:
    """Polynomial part of S/R (without ``b2``) for a NASA-9 coefficient set."""
    a1, a2, a3, a4, a5, a6, a7 = a
    return float(
        -a1 / (2 * T**2)
        - a2 / T
        + a3 * np.log(T)
        + a4 * T
        + a5 * T**2 / 2
        + a6 * T**3 / 3
        + a7 * T**4 / 4
    )


def fit_nasa9_multi(
    temperatures: Sequence[float],
    cp_values: Sequence[float],
    breakpoints: Sequence[float],
    *,
    t_ref: float = 298.15,
    mode: str | None = None,
    h_ref: float | None = None,
    s_ref: float | None = None,
    weights: Sequence[float] | None = None,
    r_ref: float = R_GLENN,
) -> tuple[NASACoefficients, ...]:
    """Fit NASA-9 coefficients across several temperature intervals.

    Fits one set of seven heat-capacity coefficients per interval, requiring
    that both ``Cp/R`` and its first temperature derivative are continuous at
    every internal breakpoint (a linear equality constraint in the
    least-squares problem). The enthalpy constant ``b1`` is anchored in the
    interval containing ``t_ref`` and propagated so that H° is continuous
    across breakpoints. Explicit modes also propagate entropy in both
    directions. Legacy fits without an entropy anchor keep b2 at zero.

    Args:
        temperatures: Temperatures in Kelvin (strictly positive).
        cp_values: Heat capacity at each temperature, in J/(mol·K).
        breakpoints: Internal boundary temperatures, strictly increasing and
            inside the data range. A point with ``T <= breakpoint`` belongs to
            the lower interval (matching pyglenn's interval convention).
        t_ref: Reference temperature for the enthalpy anchor (default 298.15).
        mode: 'relative' anchors both properties at zero. 'absolute' requires
            both references. Omitting mode preserves the deprecated legacy fit.
        h_ref: Enthalpy H° at ``t_ref`` in J/mol (absolute mode). The interval
            containing ``t_ref`` gets the ``b1`` that makes H°(t_ref) == h_ref.
        s_ref: Entropy (absolute mode) at ``t_ref`` in J/(mol·K).
        weights: Optional per-point weights (same length as ``temperatures``).
        r_ref: Reference gas constant (default :data:`~pyglenn.R_GLENN`).

    Returns:
        Tuple of :class:`~pyglenn.NASACoefficients`, one per interval in
        increasing temperature order.

    Raises:
        ValueError: If the inputs are inconsistent, contain non-positive or
            non-finite values, invalid breakpoints or weights, or an interval
            has fewer than 7 points.

    Notes:
        The continuity constraints concern the fitted Cp polynomial (value and
        first derivative), matching :func:`fit_nasa9`'s NASA-9 convention
        (``b1`` is the enthalpy constant, not ``a6``). The constrained
        least-squares problem is solved with a null-space projection of the
        continuity constraints; each interval is scaled independently to keep
        the problem well-conditioned.
    """
    T = np.asarray(temperatures, dtype=float)
    cp = np.asarray(cp_values, dtype=float)

    if T.ndim != 1 or cp.ndim != 1:
        raise ValueError('temperatures and cp_values must be one-dimensional')
    if T.size != cp.size:
        raise ValueError(
            f'temperatures and cp_values must have the same length '
            f'(got {T.size} and {cp.size})'
        )
    if not np.all(np.isfinite(T)):
        raise ValueError('temperatures must be finite')
    if np.any(T <= 0.0):
        raise ValueError('temperatures must be strictly positive')
    if not np.all(np.isfinite(cp)):
        raise ValueError('cp_values must be finite')

    t_ref = float(t_ref)
    h_ref, s_ref = _references(mode, h_ref, s_ref)
    h_ref = float(h_ref)
    r_ref = float(r_ref)
    if not np.isfinite(t_ref) or t_ref <= 0.0:
        raise ValueError('t_ref must be finite and strictly positive')
    if not np.isfinite(h_ref):
        raise ValueError('h_ref must be finite')
    if not np.isfinite(r_ref) or r_ref <= 0.0:
        raise ValueError('r_ref must be finite and strictly positive')

    if s_ref is not None:
        s_ref = float(s_ref)
        if not np.isfinite(s_ref):
            raise ValueError('s_ref must be finite')

    bps = np.asarray(breakpoints, dtype=float)
    if bps.ndim != 1 or bps.size == 0:
        raise ValueError('breakpoints must be a non-empty one-dimensional sequence')
    if not np.all(np.isfinite(bps)):
        raise ValueError('breakpoints must be finite')
    if np.any(bps <= 0.0):
        raise ValueError('breakpoints must be strictly positive')
    if np.any(np.diff(bps) <= 0.0):
        raise ValueError('breakpoints must be strictly increasing')
    if bps[0] <= float(T.min()) or bps[-1] >= float(T.max()):
        raise ValueError('breakpoints must lie strictly inside the temperature range')

    if weights is None:
        w = np.ones(T.size, dtype=float)
    else:
        w = np.asarray(weights, dtype=float)
        if w.ndim != 1 or w.size != T.size:
            raise ValueError('weights must be one-dimensional and match temperatures')
        if not np.all(np.isfinite(w)):
            raise ValueError('weights must be finite')
        if np.any(w < 0.0):
            raise ValueError('weights must be non-negative')
        if np.all(w == 0.0):
            raise ValueError('at least one weight must be positive')

    n_intervals = int(bps.size) + 1
    # Interval index per point; points at a breakpoint belong to the lower
    # interval (T <= bps[k] -> interval k), matching _select_interval.
    idx = np.searchsorted(bps, T, side='left').astype(int)

    counts = np.bincount(idx, minlength=n_intervals)
    if np.any(counts < _MIN_POINTS):
        raise ValueError(
            f'every interval needs at least {_MIN_POINTS} points '
            f'(got counts {counts.tolist()})'
        )

    y = cp / r_ref
    sqrt_w = np.sqrt(w)

    # Per-interval scaled design matrix, stacked block-diagonally.
    n_unknowns = 7 * n_intervals
    X = np.zeros((T.size, n_unknowns))
    scales = np.empty(n_intervals)
    for k in range(n_intervals):
        mask = idx == k
        Tk = T[mask]
        scales[k] = float(np.exp(np.mean(np.log(Tk))))
        uk = Tk / scales[k]
        X[mask, 7 * k : 7 * k + 7] = _basis_matrix(uk)

    X = X * sqrt_w[:, None]
    y = y * sqrt_w

    # Continuity constraints C c = 0: value and first derivative of Cp/R at
    # each breakpoint (two rows per breakpoint).
    C = np.zeros((2 * int(bps.size), n_unknowns))
    for r in range(int(bps.size)):
        Tb = float(bps[r])
        left = slice(7 * r, 7 * r + 7)
        right = slice(7 * (r + 1), 7 * (r + 1) + 7)
        u_left = Tb / float(scales[r])
        u_right = Tb / float(scales[r + 1])
        C[2 * r, left] = _basis_vector(u_left)
        C[2 * r, right] = -_basis_vector(u_right)
        C[2 * r + 1, left] = _deriv_vector(u_left) / float(scales[r])
        C[2 * r + 1, right] = -_deriv_vector(u_right) / float(scales[r + 1])

    # Solve min ||X c - y|| subject to C c = 0 with a null-space projection:
    # the feasible set is c = N z, where the columns of N span null(C).
    _, s_vals, Vt = np.linalg.svd(C, full_matrices=True)
    tol_c = float(s_vals[0]) * max(C.shape) * np.finfo(float).eps
    rank_c = int(np.sum(s_vals > tol_c))
    null_dim = n_unknowns - rank_c
    if null_dim <= 0:
        raise ValueError('continuity constraints have no feasible solution')
    N = Vt[rank_c:].T

    XN = X @ N
    z, _, rank_z, _ = np.linalg.lstsq(XN, y, rcond=None)
    if rank_z < null_dim:
        raise ValueError(
            'insufficient independent data to fit all intervals '
            '(rank deficiency in the reduced system)'
        )

    c = N @ z  # scaled coefficients, length 7 * n_intervals

    # Map scaled coefficients back to the standard NASA-9 basis per interval.
    a_coeffs: list[list[float]] = []
    for k in range(n_intervals):
        ck = c[7 * k : 7 * k + 7]
        Sk = float(scales[k])
        a_coeffs.append(
            [
                float(ck[0]) * Sk**2,
                float(ck[1]) * Sk,
                float(ck[2]),
                float(ck[3]) / Sk,
                float(ck[4]) / Sk**2,
                float(ck[5]) / Sk**3,
                float(ck[6]) / Sk**4,
            ]
        )

    # Integration constants: anchor at the interval containing t_ref, then
    # propagate so H° (and S°, when s_ref is given) are continuous.
    anchor = int(np.searchsorted(bps, t_ref, side='left'))
    b1 = [0.0] * n_intervals
    b2 = [0.0] * n_intervals

    b1[anchor] = h_ref / r_ref - t_ref * _h_poly(a_coeffs[anchor], t_ref)
    if s_ref is not None:
        b2[anchor] = s_ref / r_ref - _s_poly(a_coeffs[anchor], t_ref)

    for k in range(anchor, n_intervals - 1):
        Tb = float(bps[k])
        b1[k + 1] = b1[k] + Tb * (
            _h_poly(a_coeffs[k], Tb) - _h_poly(a_coeffs[k + 1], Tb)
        )
        if s_ref is not None:
            b2[k + 1] = b2[k] + (
                _s_poly(a_coeffs[k], Tb) - _s_poly(a_coeffs[k + 1], Tb)
            )

    for k in range(anchor, 0, -1):
        Tb = float(bps[k - 1])
        b1[k - 1] = b1[k] + Tb * (
            _h_poly(a_coeffs[k], Tb) - _h_poly(a_coeffs[k - 1], Tb)
        )
        if s_ref is not None:
            b2[k - 1] = b2[k] + (
                _s_poly(a_coeffs[k], Tb) - _s_poly(a_coeffs[k - 1], Tb)
            )

    return tuple(
        NASACoefficients(
            a1=a[0],
            a2=a[1],
            a3=a[2],
            a4=a[3],
            a5=a[4],
            a6=a[5],
            a7=a[6],
            b1=b1[k],
            b2=b2[k],
        )
        for k, a in enumerate(a_coeffs)
    )


_P = ParamSpec('_P')
_T = TypeVar('_T')


def _legacy_name(func: Callable[_P, _T]) -> Callable[_P, _T]:
    @wraps(func)
    def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> _T:
        warnings.warn(
            f'{wrapper.__name__} is deprecated. Use {func.__name__} instead.',
            DeprecationWarning,
            stacklevel=2,
        )
        return func(*args, **kwargs)

    wrapper.__name__ = func.__name__.replace('nasa9', 'nasa7')
    return wrapper


fit_nasa7 = _legacy_name(fit_nasa9)
fit_nasa7_multi = _legacy_name(fit_nasa9_multi)


def _refit_limits(
    tolerances: Mapping[str, Mapping[str, float]] | None,
) -> tuple[tuple[float, float], ...]:
    """Read finite, nonnegative per-property budgets in molar SI units."""
    if tolerances is None:
        return ((0.01, 1e-3), (10.0, 1e-3), (0.01, 1e-4))
    if not isinstance(tolerances, Mapping) or set(tolerances) != {'cp', 'h', 's'}:
        raise ValueError('provide tolerances for cp, h and s')
    limits = []
    for key in ('cp', 'h', 's'):
        pair = tolerances[key]
        if not isinstance(pair, Mapping) or set(pair) != {'atol', 'rtol'}:
            raise ValueError(f'{key} requires atol and rtol')
        atol, rtol = float(pair['atol']), float(pair['rtol'])
        if not all(math.isfinite(v) and v >= 0 for v in (atol, rtol)):
            raise ValueError('tolerances must be finite and nonnegative')
        limits.append((atol, rtol))
    return tuple(limits)


def _properties(c: NASACoefficients, t: float, r: float) -> tuple[float, float, float]:
    values = (
        r * ThermoDBQuery.calculate_cp(c, t),
        r * t * ThermoDBQuery.calculate_h(c, t),
        r * ThermoDBQuery.calculate_s(c, t),
    )
    if not all(math.isfinite(v) for v in values):
        raise ValueError('non-finite thermodynamic property')
    return values


def _refit_intervals(
    exact: tuple[IntervalData, ...], grid: tuple[float, ...], r: float
) -> tuple[IntervalData, ...]:
    """Fit interior midpoint samples. Anchor to the exact reference branch."""
    temperatures: list[float] = []
    cp: list[float] = []
    for part in exact:
        for k in range(64):
            t = part.temp_min + (part.temp_max - part.temp_min) * ((k + 0.5) / 64)
            temperatures.append(t)
            cp.append(_properties(part.coefficients, t, r)[0])
    anchor = min(max(298.15, grid[0]), grid[-1])
    base = next(i.coefficients for i in exact if anchor <= i.temp_max)
    _, h, s = _properties(base, anchor, r)
    fits: tuple[NASACoefficients, ...]
    if len(grid) == 2:
        fits = (
            fit_nasa9(
                temperatures,
                cp,
                mode='absolute',
                t_ref=anchor,
                h_ref=h,
                s_ref=s,
                r_ref=r,
            ),
        )
    else:
        fits = fit_nasa9_multi(
            temperatures,
            cp,
            grid[1:-1],
            mode='absolute',
            t_ref=anchor,
            h_ref=h,
            s_ref=s,
            r_ref=r,
        )
    return tuple(
        IntervalData(i + 1, grid[i], grid[i + 1], None, c) for i, c in enumerate(fits)
    )


def _stationary(
    source: NASACoefficients, fit: NASACoefficients, a: float, b: float
) -> set[float]:
    """Candidate extrema of Cp error and of H/S error on one smooth piece."""
    # T^2 delta Cp and T^3 delta Cp' are polynomials in u=T/scale.
    # d(delta H)/dT = delta Cp and d(delta S)/dT = delta Cp / T.
    scale = math.sqrt(a) * math.sqrt(b)
    delta = [
        (getattr(fit, f'a{i}') - getattr(source, f'a{i}')) * scale ** (i - 3)
        for i in range(1, 8)
    ]
    points = set()
    for polynomial in (delta, [v * (i - 2) for i, v in enumerate(delta)]):
        for root in np.polynomial.polynomial.polyroots(polynomial):
            if abs(root.imag) < 1e-9 and a < root.real * scale < b:
                points.add(float(root.real * scale))
    return points


_Triple = tuple[float, float, float]


def _sample_piece(
    source: NASACoefficients,
    fit: NASACoefficients,
    a: float,
    b: float,
    r: float,
    limits: tuple[tuple[float, float], ...],
) -> Iterator[tuple[float, _Triple, _Triple]]:
    points = {a, b, math.nextafter(a, b), math.nextafter(b, a)}
    points.update(_stationary(source, fit, a, b))
    points.update(
        a + (b - a) * ((1 - math.cos(math.pi * k / 32)) / 2) for k in range(1, 32)
    )
    cache: dict[
        float, tuple[tuple[float, float, float], tuple[float, float, float]]
    ] = {}

    def sample(t: float) -> tuple[_Triple, _Triple]:
        if t not in cache:
            target = _properties(source, t, r)
            approx = _properties(fit, t, r)
            diff = (
                approx[0] - target[0],
                approx[1] - target[1],
                approx[2] - target[2],
            )
            if not all(math.isfinite(v) for v in diff):
                raise ValueError('non-finite refit error')
            cache[t] = (target, diff)
        return cache[t]

    # Refine near zero crossings and local maxima of the tolerance ratio.
    def scores(t: float) -> tuple[float, ...]:
        ref, err = sample(t)
        return tuple(
            abs(e) / max(atol + rtol * abs(q), 1e-300)
            for q, e, (atol, rtol) in zip(ref, err, limits, strict=True)
        )

    for _ in range(8):
        nodes = sorted(points)
        ratios = [scores(t) for t in nodes]
        new = set()
        for j, (left, right) in enumerate(pairwise(nodes)):
            if right - left <= (b - a) * 1e-6:
                continue
            v1, e1 = sample(left)
            v2, e2 = sample(right)
            if any(x * y < 0 for x, y in zip(v1, v2, strict=True)) or any(
                x * y < 0 and max(ratios[j][i], ratios[j + 1][i]) > 1e-6
                for i, (x, y) in enumerate(zip(e1, e2, strict=True))
            ):
                new.add(left + (right - left) / 2)
            for k in (j, j + 1):
                if 0 < k < len(nodes) - 1 and any(
                    ratios[k][i] > max(1e-6, ratios[k - 1][i], ratios[k + 1][i])
                    for i in range(3)
                ):
                    new.add(left + (right - left) / 2)
        if not new - points:
            break
        points.update(new)
    for t in sorted(points):
        ref, err = sample(t)
        yield t, ref, err


def _verify_refit(
    exact: tuple[IntervalData, ...],
    fitted: tuple[IntervalData, ...],
    r: float,
    limits: tuple[tuple[float, float], ...],
) -> tuple[tuple[float, ...], tuple[PropertyError, ...]]:
    """Measure each smooth piece separately, including both one-sided endpoints."""
    temperatures: list[float] = []
    targets: list[tuple[float, float, float]] = []
    errors: list[tuple[float, float, float]] = []
    for part in exact:
        a, b = part.temp_min, part.temp_max
        source = part.coefficients
        fit = next(
            i.coefficients for i in fitted if i.temp_min <= a and b <= i.temp_max
        )
        for t, target, diff in _sample_piece(source, fit, a, b, r, limits):
            temperatures.append(t)
            targets.append(target)
            errors.append(diff)
    results = []
    for j, name in enumerate(('cp', 'h', 's')):
        atol, rtol = limits[j]
        ref = np.abs(np.asarray(targets)[:, j])
        err = np.abs(np.asarray(errors)[:, j])
        near = ref <= (atol / rtol if rtol else atol)
        relative = err[~near] / ref[~near]
        peak = float(err.max())
        rms = peak * math.sqrt(float(np.mean((err / peak) ** 2))) if peak else 0.0
        results.append(
            PropertyError(
                name,
                atol,
                rtol,
                peak,
                float(relative.max()) if relative.size else None,
                float(err[near].max()) if near.any() else None,
                rms,
                bool(np.all(err <= atol + rtol * ref)),
            )
        )
    return tuple(temperatures), tuple(results)
