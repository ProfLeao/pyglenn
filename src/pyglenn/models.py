"""Typed domain model for pyglenn thermochemical results.

These frozen dataclasses replace plain ``dict`` returns. They are converted at
the SQLite boundary via the ``from_mapping`` constructors and serialised back
with :func:`dataclasses.asdict` (or the ``to_dict`` convenience method).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class NASACoefficients:
    """NASA-9 parameters for temperature in kelvin.

    For a1 through a7 the units are K², K, 1, K⁻¹, K⁻², K⁻³ and K⁻⁴.
    The enthalpy constant b1 has units of K. The entropy constant b2
    is dimensionless. Cp/R, H/(RT) and S/R are dimensionless.
    """

    a1: float
    a2: float
    a3: float
    a4: float
    a5: float
    a6: float
    a7: float
    b1: float
    b2: float

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> NASACoefficients:
        """Build from a mapping keyed by ``a1``..``a7``, ``b1``, ``b2``."""
        keys = ('a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'b1', 'b2')
        return cls(*(float(mapping[k]) for k in keys))

    def to_dict(self) -> dict[str, float]:
        """Return the coefficients as a plain dict."""
        return asdict(self)


@dataclass(frozen=True)
class SpeciesInfo:
    """Basic metadata for a single species (no interval or coefficient data).

    ``phase_detail`` refines ``phase`` with ``'gas'``, ``'liquid'``, or
    ``'solid'``, derived from the NASA CEA ``(L)`` name marker.
    """

    id: int
    name: str
    formula: str | None = None
    phase: str | None = None
    phase_detail: str | None = None
    molecular_weight: float | None = None
    heat_of_formation_298K: float | None = None
    num_intervals: int | None = None
    comments: str | None = None
    reference_code: str | None = None

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> SpeciesInfo:
        """Build from a ``dict`` or ``sqlite3.Row``, tolerating missing keys."""

        def _get(key: str) -> Any:
            try:
                return mapping[key]  # type: ignore[index]
            except (KeyError, IndexError):
                return None

        return cls(
            id=_get('id'),
            name=_get('name'),
            formula=_get('formula'),
            phase=_get('phase'),
            phase_detail=_get('phase_detail'),
            molecular_weight=_get('molecular_weight'),
            heat_of_formation_298K=_get('heat_of_formation_298K'),
            num_intervals=_get('num_intervals'),
            comments=_get('comments'),
            reference_code=_get('reference_code'),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return the species metadata as a plain dict."""
        return asdict(self)


@dataclass(frozen=True)
class IntervalData:
    """A single temperature interval with its NASA-9 coefficients."""

    interval_number: int
    temp_min: float
    temp_max: float
    h_298_to_0: float | None
    coefficients: NASACoefficients

    def to_dict(self) -> dict[str, Any]:
        """Return the interval as a plain dict (nested coefficients included)."""
        return asdict(self)


@dataclass(frozen=True)
class ThermoProperties:
    """Thermochemical properties at a single temperature.

    ``cp`` and ``s`` are in J/(mol·K); ``h_relative`` is the absolute
    enthalpy H°(T) in J/mol (NASA-9 convention), where
    H°(298.15 K) = ΔH°f(298.15 K).
    """

    temperature: float
    cp: float
    h_relative: float
    s: float
    temp_interval: tuple[float, float]
    species_name: str
    phase: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the properties as a plain dict (tuple serialised as list)."""
        return {
            'temperature': self.temperature,
            'cp': self.cp,
            'h_relative': self.h_relative,
            's': self.s,
            'temp_interval': list(self.temp_interval),
            'species_name': self.species_name,
            'phase': self.phase,
        }


@dataclass(frozen=True)
class SpeciesData:
    """Complete species record including all intervals and coefficients."""

    id: int
    name: str
    formula: str | None = None
    phase: str | None = None
    phase_detail: str | None = None
    molecular_weight: float | None = None
    heat_of_formation_298K: float | None = None
    num_intervals: int | None = None
    comments: str | None = None
    reference_code: str | None = None
    intervals: tuple[IntervalData, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return the complete record as a plain dict with an ``intervals`` key."""
        data = asdict(self)
        data['intervals'] = [IntervalData.to_dict(i) for i in self.intervals]
        return data


@dataclass(frozen=True)
class DatabaseStats:
    """Aggregate database statistics."""

    total_species: int
    total_intervals: int
    total_coeff_sets: int
    species_by_phase: Mapping[str, int]
    avg_molecular_weight: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the statistics as a plain dict."""
        return asdict(self)


@dataclass(frozen=True)
class Mixture:
    """A thermochemical mixture defined by mole fractions.

    ``species`` is an immutable sequence of ``(species_id, mole_fraction)``
    pairs. Fractions are dimensionless and must be non-negative and sum to
    1.0 within the tolerance of :meth:`validate`.

    :meth:`validate` checks self-consistency only (sum, sign, duplicates,
    emptiness). Species-id existence is checked by the calculator, which
    owns the database connection.
    """

    species: tuple[tuple[int, float], ...]

    def validate(self, tol: float = 1e-9) -> None:
        """Validate the composition, raising ``CompositionError`` on failure.

        Checks, in order: non-empty, no duplicate species ids, non-negative
        fractions, and mole fractions summing to 1.0 within ``tol``.

        Args:
            tol: Absolute tolerance for the mole-fraction sum.

        Raises:
            CompositionError: If any check fails.
        """
        from .calculator import CompositionError  # local import: avoid cycle

        if not math.isfinite(tol) or tol < 0:
            raise CompositionError('invalid composition tolerance')
        if not self.species:
            raise CompositionError('mixture has no species')

        total = 0.0
        seen: set[int] = set()
        for species_id, fraction in self.species:
            if species_id in seen:
                raise CompositionError(f'duplicate species id {species_id} in mixture')
            seen.add(species_id)
            if not math.isfinite(fraction):
                raise CompositionError('mole fractions must be finite')
            if fraction < 0.0:
                raise CompositionError(
                    f'negative mole fraction {fraction!r} for species id {species_id}'
                )
            total += fraction

        if abs(total - 1.0) > tol:
            raise CompositionError(
                f'mole fractions sum to {total!r}, expected 1.0 (tolerance {tol})'
            )

    def to_dict(self) -> dict[str, Any]:
        """Return the mixture as a plain dict (fractions serialised as lists)."""
        return {'species': [[sid, x] for sid, x in self.species]}


@dataclass(frozen=True)
class MixedProperties:
    """Thermochemical properties of a mixture at a single temperature.

    ``*_molar`` values are per mole of mixture; ``*_mass`` values are per
    kilogram of mixture. ``h_molar`` is the absolute enthalpy H°(T) in the
    NASA-9 convention (H°(298.15 K) = ΔH°f). ``molar_mass`` is the
    mole-fraction-weighted mean molar mass (arithmetic mean) in kg/mol.
    """

    temperature: float
    cp_mass: float  # J/(kg·K)
    h_mass: float  # J/kg
    s_mass: float  # J/(kg·K)
    cp_molar: float  # J/(mol·K)
    h_molar: float  # J/mol
    s_molar: float  # J/(mol·K)
    molar_mass: float  # kg/mol

    def to_dict(self) -> dict[str, Any]:
        """Return the properties as a plain dict."""
        return asdict(self)


@dataclass(frozen=True)
class PhaseRecord:
    """One source occurrence with its own Kelvin intervals and provenance."""

    species_id: int
    name: str
    record_id: int | None
    phase_code: int | None
    phase_detail: str | None
    dataset: str | None
    source_line: int | None
    reference_code: str | None
    comments: str | None
    intervals: tuple[tuple[float, float], ...]
    status: str


@dataclass(frozen=True)
class PhaseTransition:
    """Fit boundary or physical event. Differences are upper minus lower.

    Temperature in K, pressure in Pa, enthalpy and Gibbs residual in J/mol,
    entropy in J/(mol K). Missing evidence never produces a zero residual.
    """

    lower_id: int | None
    upper_id: int | None
    lower_name: str
    upper_name: str
    temperature: float
    kind: str
    status: str
    dataset: str | None = None
    pressure_pa: float | None = None
    evidence: str | None = None
    delta_h: float | None = None
    delta_s: float | None = None
    gibbs_residual: float | None = None


@dataclass(frozen=True)
class PropertyError:
    """Sampled molar errors for one refitted property, in SI units."""

    property_name: str
    atol: float
    rtol: float
    max_absolute_error: float
    max_relative_error: float | None
    near_zero_absolute_error: float | None
    rmse: float
    passed: bool


@dataclass(frozen=True)
class MixtureCoefficients:
    """Equivalent NASA-9 fits for a fixed composition, without gas corrections.

    The diagnostics refer to sampled refit error. Exact combinations have
    no approximation metrics. On the verification grid, repeated boundaries
    represent independent evaluations of the two limiting branches.
    """

    mixture: Mixture
    temperature_intervals: tuple[IntervalData, ...]
    method: str
    r_ref: float
    reference_temperature: float | None = None
    h_ref: float | None = None
    s_ref: float | None = None
    diagnostics: tuple[PropertyError, ...] = ()
    verification_grid: tuple[float, ...] = ()

    @property
    def is_exact(self) -> bool:
        return self.method == 'exact'

    @property
    def coefficients(self) -> tuple[NASACoefficients, ...]:
        return tuple(i.coefficients for i in self.temperature_intervals)

    @property
    def tolerances(self) -> dict[str, dict[str, float]]:
        return {
            d.property_name: {'atol': d.atol, 'rtol': d.rtol} for d in self.diagnostics
        }

    @property
    def max_relative_error(self) -> dict[str, float | None]:
        return {d.property_name: d.max_relative_error for d in self.diagnostics}

    @property
    def max_absolute_error(self) -> dict[str, float]:
        return {d.property_name: d.max_absolute_error for d in self.diagnostics}

    @property
    def rmse(self) -> dict[str, float]:
        return {d.property_name: d.rmse for d in self.diagnostics}

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), 'is_exact': self.is_exact}


@dataclass(frozen=True)
class DiscrepancyResult:
    """Signed PyGlenn minus reference in molar SI. H is relative to 298.15 K."""

    species_id: int
    temperature: float
    status: str
    source: str | None = None
    reason: str | None = None
    delta_cp: float | None = None
    delta_h: float | None = None
    delta_s: float | None = None
    reference_interval: tuple[float, float] | None = None


_ORDER = ('a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'b1', 'b2')
_UNITS = ('K^2', 'K', '1', 'K^-1', 'K^-2', 'K^-3', 'K^-4', 'K', '1')


@dataclass(frozen=True)
class CoefficientModel:
    """Joint errors centered on the active NASA-9 coefficients."""

    covariance: Sequence[Sequence[float]] | np.ndarray
    source: str
    parameter_order: tuple[str, ...] = _ORDER
    units: tuple[str, ...] = _UNITS
    distribution: str | None = None
    sampler: Callable[[np.random.Generator, int], np.ndarray] | None = None

    def __post_init__(self) -> None:
        if self.distribution not in (None, 'normal') or (
            self.sampler is not None
            and (self.distribution or not callable(self.sampler))
        ):
            raise ValueError('Choose either normal or a custom joint sampler')
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError('Missing covariance source')
        if self.parameter_order != _ORDER or self.units != _UNITS:
            raise ValueError('Expected canonical NASA-9 order and kelvin units')
        a = np.asarray(self.covariance, dtype=float)
        if a.shape != (9, 9) or not np.isfinite(a).all() or (a.diagonal() < 0).any():
            raise ValueError(
                'Expected finite 9 by 9 covariance with nonnegative variances'
            )
        object.__setattr__(
            self, 'covariance', tuple(tuple(map(float, row)) for row in a)
        )
        self._factor()

    def _factor(self) -> np.ndarray:
        """Return D times the principal square root of the correlation matrix."""
        a = np.asarray(self.covariance)
        d = np.sqrt(a.diagonal())
        if np.any(a[d == 0]) or np.any(a[:, d == 0]):
            raise ValueError('Nonzero covariance for a constant coefficient')
        scale = np.where(d == 0, 1, d)
        with np.errstate(over='ignore', invalid='ignore'):
            corr = a / scale[:, None] / scale
        if (
            not np.isfinite(corr).all()
            or np.max(abs(corr)) > 1 + 1e-12
            or not np.allclose(corr, corr.T, rtol=0, atol=1e-12)
        ):
            raise ValueError('Invalid or asymmetric correlation')
        values, vectors = np.linalg.eigh((corr + corr.T) / 2)
        if values.min() < -1e-12:
            raise ValueError('Covariance must be positive semidefinite')
        # The final rotation cancels eigenvector signs and arbitrary basis
        # choices in repeated eigenspaces for the same seeded normal draws.
        root = (vectors * np.sqrt(values.clip(min=0))) @ vectors.T
        return d[:, None] * root


@dataclass(frozen=True)
class UncertaintyResult:
    """Fixed-temperature moments in order Cp, H, S (molar SI)."""

    species_id: int
    temperature: float
    origin: str
    status: str
    reason: str | None = None
    source: str | None = None
    mean: tuple[float, ...] | None = None
    covariance: tuple[tuple[float, ...], ...] | None = None
    std: tuple[float, ...] | None = None
    monte_carlo: MonteCarloResult | None = None


@dataclass(frozen=True)
class MonteCarloConfig:
    """Per-replicate budget. Targets are (estimator, atol, rtol) triples."""

    seed: int
    max_samples: int
    batch_size: int = 1024
    replicates: int = 4
    min_samples: int = 2
    targets: tuple[tuple[str, float, float], ...] = ()
    quantiles: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        for x in (
            self.seed,
            self.max_samples,
            self.batch_size,
            self.replicates,
            self.min_samples,
        ):
            if type(x) is not int or x < 0:
                raise ValueError('Expected nonnegative integers')
        if (
            self.batch_size < 1
            or self.replicates < 2
            or not 2 <= self.min_samples <= self.max_samples
        ):
            raise ValueError('Invalid Monte Carlo budget')
        if any(not 0 < q < 1 for q in self.quantiles):
            raise ValueError('Invalid quantile')
        keys = {'mean', 'std', 'variance', *(f'q{q}' for q in self.quantiles)}
        for k, a, r in self.targets:
            if k not in keys or not all(math.isfinite(v) and v >= 0 for v in (a, r)):
                raise ValueError('Invalid precision target')
        object.__setattr__(self, 'targets', tuple(tuple(t) for t in self.targets))
        object.__setattr__(self, 'quantiles', tuple(self.quantiles))


@dataclass(frozen=True)
class MonteCarloResult:
    """Replicate-average estimates and standard errors, each in Cp/H/S order."""

    config: MonteCarloConfig
    distribution: str
    samples_per_replicate: int
    batches: int
    converged: bool | None
    estimates: tuple[tuple[str, tuple[float, ...]], ...]
    standard_errors: tuple[tuple[str, tuple[float, ...]], ...]
