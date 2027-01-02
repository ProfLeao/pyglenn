#!/usr/bin/env python3
"""
Thermochemical properties calculator.

Computes Cp(T), H°(T), S°(T) from NASA polynomial coefficients
stored in a SQLite database.

All values returned as floats in standard units:
  Cp, S°  → J/(mol·K)
  H°      → J/mol
"""

from __future__ import annotations

import logging
import math
import sqlite3
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import fields, replace
from importlib import resources
from itertools import groupby, pairwise
from typing import Any, overload

import numpy as np

from .database import R_GLENN, R_UNIVERSAL, ThermoDBQuery
from .fitting import _properties, _refit_intervals, _refit_limits, _verify_refit
from .models import (
    CoefficientModel,
    DiscrepancyResult,
    IntervalData,
    MixedProperties,
    Mixture,
    MixtureCoefficients,
    MonteCarloConfig,
    MonteCarloResult,
    NASACoefficients,
    PhaseRecord,
    PhaseTransition,
    SpeciesData,
    SpeciesInfo,
    ThermoProperties,
    UncertaintyResult,
)

_OMITTED = object()


def _jacobian(t: float, r: float) -> np.ndarray:
    """Exact partials for dimensional Cp, H and S at fixed temperature."""
    return r * np.array(
        [
            [t**-2, t**-1, 1, t, t**2, t**3, t**4, 0, 0],
            [-1 / t, math.log(t), t, t**2 / 2, t**3 / 3, t**4 / 4, t**5 / 5, 1, 0],
            [-0.5 / t**2, -1 / t, math.log(t), t, t**2 / 2, t**3 / 3, t**4 / 4, 0, 1],
        ]
    )


def _simulate(
    model: CoefficientModel, cfg: MonteCarloConfig, j: np.ndarray, nominal: np.ndarray
) -> MonteCarloResult:
    """Merge block moments of deviations. Only empirical quantiles need storage."""
    if model.distribution is None and model.sampler is None:
        raise ValueError('Specify a joint distribution or sampler')
    factor = model._factor()
    rngs = [
        np.random.default_rng(s)
        for s in np.random.SeedSequence(cfg.seed).spawn(cfg.replicates)
    ]
    means = np.zeros((cfg.replicates, 3))
    sums = np.zeros_like(means)
    history: list[list[np.ndarray]] = [[] for _ in rngs]
    n = batches = 0
    converged = None
    estimates: dict[str, np.ndarray] = {}
    errors: dict[str, np.ndarray] = {}
    while n < cfg.max_samples:
        size = min(cfg.batch_size, cfg.max_samples - n)
        for i, rng in enumerate(rngs):
            draws = (
                rng.standard_normal((size, 9)) @ factor.T
                if model.sampler is None
                else np.asarray(model.sampler(rng, size), dtype=float)
            )
            if draws.shape != (size, 9) or not np.isfinite(draws).all():
                raise ValueError('Expected finite joint errors of shape (n,9)')
            y = draws @ j.T
            avg = y.mean(axis=0)
            diff = avg - means[i]
            sums[i] += np.sum((y - avg) ** 2, axis=0) + diff**2 * (
                n * size / (n + size)
            )
            means[i] += diff * (size / (n + size))
            if cfg.quantiles:
                history[i].append(y)
        n += size
        batches += 1
        if n < cfg.min_samples or (not cfg.targets and n < cfg.max_samples):
            continue
        variance = sums / (n - 1)
        stats = {
            'mean': means + nominal,
            'variance': variance,
            'std': np.sqrt(variance),
        }
        if cfg.quantiles:
            data = np.stack([np.concatenate(blocks) for blocks in history])
            for q in cfg.quantiles:
                stats[f'q{q}'] = np.quantile(data, q, axis=1) + nominal
        for key, values in stats.items():
            estimates[key] = values.mean(axis=0)
            errors[key] = values.std(axis=0, ddof=1) / math.sqrt(cfg.replicates)
            if not np.isfinite([estimates[key], errors[key]]).all():
                raise ValueError('Nonfinite simulation results')
        if cfg.targets:
            converged = all(
                np.all(errors[k] <= a + r * abs(estimates[k]))
                for k, a, r in cfg.targets
            )
            if converged:
                break
    return MonteCarloResult(
        cfg,
        model.distribution or 'custom',
        n,
        batches,
        converged,
        tuple((k, tuple(map(float, v))) for k, v in estimates.items()),
        tuple((k, tuple(map(float, v))) for k, v in errors.items()),
    )


logger = logging.getLogger(__name__)


class ThermoCalcError(Exception):
    """Base exception for thermochemical calculation errors."""

    pass


class DatabaseNotConnectedError(ThermoCalcError):
    """Raised when attempting calculation without a database connection."""

    pass


class SpeciesNotFoundError(ThermoCalcError):
    """Raised when a species ID is not found in the database."""

    def __init__(self, species_id: int) -> None:
        self.species_id = species_id
        super().__init__(f'Species ID {species_id} not found in database')


class TemperatureOutOfRangeError(ThermoCalcError):
    """Raised when the requested temperature is outside valid intervals.

    Carries the requested temperature, the species name, and the overall
    valid temperature bounds (when known).
    """

    def __init__(
        self,
        temperature: float,
        species_name: str | None = None,
        temp_bounds: tuple[float, float] | None = None,
    ) -> None:
        self.temperature = temperature
        self.species_name = species_name
        self.temp_bounds = temp_bounds
        message = f'Temperature {temperature:.1f} K out of valid range'
        if species_name:
            message += f" for species '{species_name}'"
        if temp_bounds is not None:
            message += f' (valid range: {temp_bounds[0]:.1f}-{temp_bounds[1]:.1f} K)'
        super().__init__(message)


class CompositionError(ThermoCalcError):
    """Raised when a mixture composition is invalid."""

    pass


class ThermochemicalCalculator:
    """High-level interface for calculating thermochemical properties.

    Uses the bundled ``thermo.db`` by default — no manual build step needed.

    Supports context-manager protocol for automatic connection management::

        with ThermochemicalCalculator() as calc:
            props = calc.calculate_properties(species_id, 1000.0)
    """

    def __init__(self, db_file: str | None = None) -> None:
        if db_file is None:
            # Use the bundled thermo.db shipped with the package
            db_path = resources.files('pyglenn.data') / 'thermo.db'
            db_file = str(db_path)
        self.db: ThermoDBQuery = ThermoDBQuery(db_file)
        self._connected: bool = False
        self.r_ref: float = R_UNIVERSAL

    # ------------------------------------------------------------------
    # Context manager protocol
    # ------------------------------------------------------------------
    def __enter__(self) -> ThermochemicalCalculator:
        """Enter context manager — connects to database."""
        self.connect()
        return self

    def __exit__(
        self,
        exc_type: type | None,
        exc_val: BaseException | None,
        exc_tb: Any | None,
    ) -> None:
        """Exit context manager — closes database connection."""
        self.close()

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------
    @property
    def connected(self) -> bool:
        """Whether the calculator is connected to the database."""
        return self._connected

    def connect(self) -> bool:
        """Connect to the database.

        Returns:
            True if connection succeeded, False otherwise.
        """
        if self.db.connect():
            self.r_ref = self.db.get_gas_constant_ref()
            self._connected = True
            return True
        return False

    def close(self) -> None:
        """Close the database connection."""
        self.db.close()
        self._connected = False
        self.r_ref = R_UNIVERSAL

    # ------------------------------------------------------------------
    # Species lookup
    # ------------------------------------------------------------------
    def get_available_species(
        self,
        search_pattern: str = '',
        exact_match: bool = False,
        phase_detail: str | None = None,
        case_sensitive: bool = False,
    ) -> list[SpeciesInfo]:
        """
        Return a list of available species, optionally filtered by name.

        Args:
            search_pattern: Optional substring to filter species names.
            exact_match: Match the full species name instead of searching
                for a substring in the name or formula.
            phase_detail: Optional 'gas'|'liquid'|'solid' filter.
            case_sensitive: Respect capitalization (e.g. CO and Co). Defaults
                to False. Case-sensitive substring searches treat the
                search text literally.

        Returns:
            List of SpeciesInfo with id, name, phase, phase_detail,
            molecular_weight.
        """
        if not self._connected:
            logger.warning('get_available_species called without connection')
            return []

        if search_pattern:
            return self.db.find_species(
                search_pattern,
                exact_match=exact_match,
                phase_detail=phase_detail,
                case_sensitive=case_sensitive,
            )

        return self.db.list_all_species(phase_detail=phase_detail)

    # ------------------------------------------------------------------
    # Core calculations
    # ------------------------------------------------------------------
    def phase_records(self, species_id: int) -> tuple[PhaseRecord, ...]:
        """Return ordered source records or one explicitly unverified legacy view."""
        if not self.connected:
            raise DatabaseNotConnectedError('phase_records requires a connection')
        rows = self.db._phase_rows(species_id)
        if not rows:
            species = self.db.get_species_data(species_id)
            if species is None:
                raise SpeciesNotFoundError(species_id)
            return (
                PhaseRecord(
                    species_id,
                    species.name,
                    None,
                    None,
                    species.phase_detail,
                    None,
                    None,
                    species.reference_code,
                    species.comments,
                    tuple((i.temp_min, i.temp_max) for i in species.intervals),
                    'insufficient_evidence',
                ),
            )
        result = []
        for record_id, group in groupby(rows, key=lambda row: row['id']):
            parts = list(group)
            first = parts[0]
            linked = all(p['interval_id'] is not None for p in parts)
            result.append(
                PhaseRecord(
                    species_id,
                    first['name'],
                    record_id,
                    first['phase_code'],
                    first['phase_detail'],
                    first['dataset'],
                    first['source_line'],
                    first['reference_code'],
                    first['comments'],
                    tuple((p['temp_min'], p['temp_max']) for p in parts),
                    'linked' if linked else 'insufficient_evidence',
                )
            )
        return tuple(result)

    def phase_transitions(self, species_id: int) -> tuple[PhaseTransition, ...]:
        """Return boundaries touching this species, ordered by temperature.

        Only documented first-order events at the same standard conditions
        have thermodynamic jumps. No acceptance threshold is implied.
        """
        records = self.phase_records(species_id)
        events = []
        for record in records:
            for left, right in pairwise(record.intervals):
                if left[1] != right[0]:
                    continue
                known = record.record_id is not None
                events.append(
                    PhaseTransition(
                        record.record_id,
                        record.record_id,
                        record.name,
                        record.name,
                        left[1],
                        'fit_boundary' if known else 'undetermined',
                        record.status,
                        record.dataset,
                    )
                )
        if records[0].record_id is not None:
            for row in self.db._phase_boundaries(species_id):
                events.append(self._phase_event(row))
        return tuple(sorted(events, key=lambda event: event.temperature))

    def _phase_event(self, row: sqlite3.Row) -> PhaseTransition:
        t = row['temperature']
        event = PhaseTransition(
            row['lower_id'],
            row['upper_id'],
            row['lower_name'],
            row['upper_name'],
            t,
            row['kind'],
            'insufficient_evidence',
            row['dataset'],
            row['pressure_pa'],
            row['evidence'],
        )
        if (
            event.kind != 'first_order'
            or not event.evidence
            or event.pressure_pa != 101325
            or not math.isfinite(t)
            or t <= 0
            or row['dataset'] != row['upper_dataset']
            or not row['lower_composition']
            or row['lower_composition'] != row['upper_composition']
            or self.r_ref != R_GLENN
        ):
            return event
        # Select each source interval by ID, not by the shared temperature:
        # a scalar lookup can return the lower branch for both evaluations.
        lower = self.db._phase_fit(row['left_fit'])
        upper = self.db._phase_fit(row['right_fit'])
        if lower is None or upper is None:
            return event
        dh = (
            self.r_ref
            * t
            * (self.db.calculate_h(upper, t) - self.db.calculate_h(lower, t))
        )
        ds = self.r_ref * (
            self.db.calculate_s(upper, t) - self.db.calculate_s(lower, t)
        )
        residual = dh - t * ds
        if not all(math.isfinite(v) for v in (dh, ds, residual)):
            return event
        return replace(
            event, status='evaluated', delta_h=dh, delta_s=ds, gibbs_residual=residual
        )

    def calculate_properties(
        self, species_id: int, temperature: float
    ) -> ThermoProperties:
        """
        Calculate thermochemical properties at a given temperature.

        Args:
            species_id: Database ID of the species.
            temperature: Temperature in Kelvin.

        Returns:
            ThermoProperties with temperature, cp, h_relative, s,
            temp_interval, species_name, and phase. ``h_relative`` is the
            absolute H°(T) (NASA-9 convention): H°(298.15 K) equals the
            standard enthalpy of formation.

        Raises:
            DatabaseNotConnectedError: If not connected to database.
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If temperature is outside all
                valid intervals for the species.
        """
        if not self._connected:
            raise DatabaseNotConnectedError(
                'calculate_properties called without database connection'
            )

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            raise SpeciesNotFoundError(species_id)

        interval_data = self.db.get_species_for_temperature(species_id, temperature)
        if interval_data is None:
            bounds = self.db.get_temperature_bounds(species_id)
            raise TemperatureOutOfRangeError(temperature, species_info.name, bounds)

        coeffs = interval_data.coefficients

        # Dimensionless properties (÷ R)
        cp_r = self.db.calculate_cp(coeffs, temperature)
        h_rt = self.db.calculate_h(coeffs, temperature)
        s_r = self.db.calculate_s(coeffs, temperature)

        # Convert to absolute units
        cp = cp_r * self.r_ref  # J/(mol·K)
        h_relative = h_rt * self.r_ref * temperature  # J/mol
        s = s_r * self.r_ref  # J/(mol·K)

        return ThermoProperties(
            temperature=temperature,
            cp=cp,
            h_relative=h_relative,
            s=s,
            temp_interval=(interval_data.temp_min, interval_data.temp_max),
            species_name=species_info.name,
            phase=species_info.phase,
        )

    def calculate_formation_enthalpy(self, species_id: int) -> float | None:
        """
        Get enthalpy of formation at 298.15 K in J/mol.

        Args:
            species_id: Database ID of the species.

        Returns:
            Enthalpy of formation in J/mol, or None if not available.
        """
        if not self._connected:
            logger.warning('calculate_formation_enthalpy called without connection')
            return None

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            return None

        return species_info.heat_of_formation_298K

    def calculate_enthalpy_change(
        self, species_id: int, T1: float, T2: float
    ) -> float | None:
        """
        Calculate H°(T₂) − H°(T₁) in J/mol.

        Each endpoint uses its own valid interval. A common boundary
        does not guarantee continuity across a phase transition.
        Check phase records before interpreting the difference as
        single-phase sensible heating.

        Args:
            species_id: Database ID of the species.
            T1: Initial temperature in Kelvin.
            T2: Final temperature in Kelvin.

        Returns:
            Enthalpy change in J/mol.

        Raises:
            DatabaseNotConnectedError: If not connected to database.
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If either T1 or T2 is outside
                valid intervals.
        """
        if not self._connected:
            logger.warning('calculate_enthalpy_change called without connection')
            return None

        props_t1 = self.calculate_properties(species_id, T1)
        props_t2 = self.calculate_properties(species_id, T2)

        return float(props_t2.h_relative - props_t1.h_relative)

    def h_sensible_to(
        self, species_id: int, temperature: float, t_ref: float = 298.15
    ) -> float | None:
        """Sensible enthalpy H°(T) − H°(t_ref) in J/mol.

        This calls :meth:`calculate_enthalpy_change` with 298.15 K
        as the default reference. Both endpoints must be in the species
        domain. Check that they belong to the same phase.

        Args:
            species_id: Database ID of the species.
            temperature: Final temperature in Kelvin.
            t_ref: Reference temperature in Kelvin (default 298.15).

        Returns:
            Sensible enthalpy change in J/mol, or None if not connected.

        Raises:
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If ``temperature`` or ``t_ref`` is
                outside the valid intervals.
        """
        return self.calculate_enthalpy_change(species_id, t_ref, temperature)

    def calculate_properties_range(
        self,
        species_id: int,
        temps: Sequence[float],
        *,
        strict: bool = False,
    ) -> list[ThermoProperties]:
        """Calculate properties for many temperatures, loading data once.

        Loads the species intervals a single time and evaluates all
        temperatures in memory, preserving input order.

        Args:
            species_id: Database ID of the species.
            temps: Sequence of temperatures in Kelvin.
            strict: If True, raise on an out-of-range temperature.
                    If False (default), out-of-range values are skipped.

        Returns:
            Ordered list of ThermoProperties.

        Raises:
            DatabaseNotConnectedError: If not connected to database.
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If ``strict`` and a temperature is
                outside the valid intervals.
        """
        if not self._connected:
            raise DatabaseNotConnectedError(
                'calculate_properties_range called without database connection'
            )

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            raise SpeciesNotFoundError(species_id)

        species_data = self.db.get_species_data(species_id)
        if species_data is None:
            raise SpeciesNotFoundError(species_id)

        intervals = species_data.intervals
        bounds = ThermochemicalCalculator._overall_bounds(intervals)

        results: list[ThermoProperties] = []
        for temp in temps:
            interval = ThermochemicalCalculator._select_interval(intervals, temp)
            if interval is None:
                if strict:
                    raise TemperatureOutOfRangeError(temp, species_info.name, bounds)
                continue

            coeffs = interval.coefficients
            cp_r = self.db.calculate_cp(coeffs, temp)
            h_rt = self.db.calculate_h(coeffs, temp)
            s_r = self.db.calculate_s(coeffs, temp)

            results.append(
                ThermoProperties(
                    temperature=temp,
                    cp=cp_r * self.r_ref,
                    h_relative=h_rt * self.r_ref * temp,
                    s=s_r * self.r_ref,
                    temp_interval=(interval.temp_min, interval.temp_max),
                    species_name=species_info.name,
                    phase=species_info.phase,
                )
            )
        return results

    def discrepancy(self, species_id: int, temperature: float) -> DiscrepancyResult:
        """Compare Cp, sensible H and S with the local Shomate transcription."""
        p = self.calculate_properties(species_id, temperature)
        rows = self.db._shomate(species_id)
        if not rows:
            return DiscrepancyResult(
                species_id, temperature, 'unavailable', reason='No Shomate reference'
            )
        for row in rows:
            if row['lo'] <= temperature <= row['hi']:
                break
        else:
            return DiscrepancyResult(
                species_id,
                temperature,
                'unavailable',
                rows[0]['source'],
                'Outside Shomate domain',
            )
        try:
            anchor = self.calculate_properties(species_id, 298.15)
        except TemperatureOutOfRangeError:
            return DiscrepancyResult(
                species_id,
                temperature,
                'unavailable',
                row['source'],
                'Missing 298.15 K anchor',
            )
        t = temperature / 1000
        a, b, c, d, e, f, g, h = (row[k] for k in 'abcdefgh')
        cp = a + b * t + c * t**2 + d * t**3 + e / t**2
        dh = 1000 * (a * t + b * t**2 / 2 + c * t**3 / 3 + d * t**4 / 4 - e / t + f - h)
        s = a * math.log(t) + b * t + c * t**2 / 2 + d * t**3 / 3 - e / (2 * t**2) + g
        return DiscrepancyResult(
            species_id,
            temperature,
            'available',
            row['source'],
            delta_cp=p.cp - cp,
            delta_h=p.h_relative - anchor.h_relative - dh,
            delta_s=p.s - s,
            reference_interval=(row['lo'], row['hi']),
        )

    @overload
    def uncertainty(
        self, species_id: int, temperature: float
    ) -> dict[str, Any] | None: ...

    @overload
    def uncertainty(
        self,
        species_id: int,
        temperature: float,
        *,
        model: CoefficientModel | None,
        monte_carlo: MonteCarloConfig | None = None,
    ) -> UncertaintyResult: ...

    def uncertainty(
        self,
        species_id: int,
        temperature: float,
        *,
        model: object = _OMITTED,
        monte_carlo: MonteCarloConfig | None = None,
    ) -> UncertaintyResult | dict[str, Any] | None:
        """Propagate joint covariance. Explicit None requests a database model."""
        if model is _OMITTED:
            if monte_carlo is not None:
                raise TypeError('Monte Carlo requires an explicit model')
            warnings.warn(
                'Legacy summary is deprecated. Use discrepancy() '
                'or uncertainty(..., model=None) for UQ.',
                DeprecationWarning,
                stacklevel=2,
            )
            return self._legacy_summary(species_id, temperature)
        p = self.calculate_properties(species_id, temperature)
        origin = 'external'
        if model is None:
            origin = 'database'
            interval = self.db.get_species_for_temperature(species_id, temperature)
            assert interval is not None
            try:
                model = self.db._coefficient_model(species_id, interval.interval_number)
            except (ValueError, TypeError, OverflowError, np.linalg.LinAlgError):
                return UncertaintyResult(
                    species_id,
                    temperature,
                    origin,
                    'unavailable',
                    'Invalid or ambiguous database covariance',
                )
            if model is None:
                return UncertaintyResult(
                    species_id,
                    temperature,
                    origin,
                    'unavailable',
                    'No documented covariance for this interval',
                )
        if not isinstance(model, CoefficientModel):
            raise TypeError('Expected CoefficientModel or None')
        # J L (J L)^T avoids cancellation for nearly singular covariance.
        mapped = _jacobian(temperature, self.r_ref) @ model._factor()
        cov = mapped @ mapped.T
        if not np.isfinite(cov).all():
            raise ValueError('Nonfinite propagated covariance')
        result = UncertaintyResult(
            species_id,
            temperature,
            origin,
            'available',
            source=model.source,
            mean=(p.cp, p.h_relative, p.s),
            covariance=tuple(tuple(map(float, row)) for row in cov),
            std=tuple(map(float, np.sqrt(cov.diagonal()))),
        )

        if monte_carlo is None:
            return result
        simulation = _simulate(
            model,
            monte_carlo,
            _jacobian(temperature, self.r_ref),
            np.array(result.mean),
        )
        return replace(result, monte_carlo=simulation)

    def _legacy_summary(
        self, species_id: int, temperature: float
    ) -> dict[str, Any] | None:
        if not self._connected:
            raise DatabaseNotConnectedError(
                'uncertainty called without database connection'
            )

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            raise SpeciesNotFoundError(species_id)

        envelope = self.db.get_uncertainty(species_id)
        if envelope is None:
            return None

        if self.db.get_species_for_temperature(species_id, temperature) is None:
            bounds = self.db.get_temperature_bounds(species_id)
            raise TemperatureOutOfRangeError(temperature, species_info.name, bounds)

        return {
            'species_id': species_id,
            'species_name': species_info.name,
            'temperature': temperature,
            'cp_rel_bias': envelope['cp_rel_bias'],
            'cp_rel_2sigma': envelope['cp_rel_2sigma'],
            'h_rel_bias': envelope['h_rel_bias'],
            'h_rel_2sigma': envelope['h_rel_2sigma'],
            's_abs_2sigma': envelope['s_abs_2sigma'],
            'n_ref_points': envelope['n_ref_points'],
            'source': envelope['source'],
        }

    def dcp_dt(self, species_id: int, temperature: float) -> float:
        """Derivative of Cp with respect to temperature, in J/(mol·K²).

        Analytical derivative of the NASA-9 Cp polynomial (Equation 1),
        denormalized with the dataset reference gas constant.

        Args:
            species_id: Database ID of the species.
            temperature: Temperature in Kelvin.

        Returns:
            dCp/dT in J/(mol·K²).

        Raises:
            DatabaseNotConnectedError: If not connected to database.
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If temperature is outside all
                valid intervals for the species.
        """
        if not self._connected:
            raise DatabaseNotConnectedError('dcp_dt called without database connection')

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            raise SpeciesNotFoundError(species_id)

        interval = self.db.get_species_for_temperature(species_id, temperature)
        if interval is None:
            bounds = self.db.get_temperature_bounds(species_id)
            raise TemperatureOutOfRangeError(temperature, species_info.name, bounds)

        a = interval.coefficients
        T = temperature
        dcp_r_dt = (
            -2 * a.a1 / T**3
            - a.a2 / T**2
            + a.a4
            + 2 * a.a5 * T
            + 3 * a.a6 * T**2
            + 4 * a.a7 * T**3
        )
        return dcp_r_dt * self.r_ref

    def gamma(self, species_id: int, temperature: float) -> float:
        """Specific heat ratio Cp/Cv, assuming an ideal gas.

        For an ideal gas Cv = Cp - R, so gamma = Cp / (Cp - r_ref), where
        ``r_ref`` is the dataset reference gas constant.

        Args:
            species_id: Database ID of the species.
            temperature: Temperature in Kelvin.

        Returns:
            Dimensionless ratio Cp/Cv.

        Raises:
            DatabaseNotConnectedError: If not connected to database.
            SpeciesNotFoundError: If species_id is not in the database.
            TemperatureOutOfRangeError: If temperature is outside all
                valid intervals for the species.
        """
        if not self._connected:
            raise DatabaseNotConnectedError('gamma called without database connection')

        species_info = self.db.get_species_info(species_id)
        if species_info is None:
            raise SpeciesNotFoundError(species_id)

        interval = self.db.get_species_for_temperature(species_id, temperature)
        if interval is None:
            bounds = self.db.get_temperature_bounds(species_id)
            raise TemperatureOutOfRangeError(temperature, species_info.name, bounds)

        cp_r = self.db.calculate_cp(interval.coefficients, temperature)
        cp = cp_r * self.r_ref
        return cp / (cp - self.r_ref)

    def mixture_coefficients(
        self,
        mixture: Mixture,
        *,
        breakpoints: Sequence[float] | None = None,
        strict: bool = False,
        tolerances: Mapping[str, Mapping[str, float]] | None = None,
    ) -> MixtureCoefficients:
        """Combine fixed-composition standard-state coefficients by mole fraction.

        Supply all partition endpoints in K to request a different grid.
        Removing a necessary boundary requires a verified approximation
        and emits a RuntimeWarning. Strict mode forbids approximations.
        Defaults (atol, rtol) for cp, h, s in molar SI units are (0.01, 1e-3),
        (10, 1e-3), (0.01, 1e-4). Supply all three pairs to override them.
        """
        grid = None if breakpoints is None else tuple(float(t) for t in breakpoints)
        exact = self._exact_mixture(mixture, grid)
        if grid is None or len(exact) == len(grid) - 1:
            return MixtureCoefficients(mixture, exact, 'exact', self.r_ref)
        if strict:
            raise ValueError('strict mode forbids removing a required boundary')
        limits = _refit_limits(tolerances)
        try:
            fitted = _refit_intervals(exact, grid, self.r_ref)
            points, stats = _verify_refit(exact, fitted, self.r_ref, limits)
        except (ArithmeticError, np.linalg.LinAlgError) as exc:
            raise ValueError('numerical failure during NASA-9 refit') from exc
        violations = [v.property_name for v in stats if not v.passed]
        if violations:
            raise ValueError('refit exceeds tolerance for ' + ', '.join(violations))
        t_ref = min(max(298.15, grid[0]), grid[-1])
        branch = next(i.coefficients for i in exact if t_ref <= i.temp_max)
        _, h, s = _properties(branch, t_ref, self.r_ref)
        warnings.warn(
            'NASA-9 mixture refit accepted on the verification grid. '
            'Inspect diagnostics for sampled errors.',
            RuntimeWarning,
            stacklevel=2,
        )
        return MixtureCoefficients(
            mixture, fitted, 'refit', self.r_ref, t_ref, h, s, stats, points
        )

    def _exact_mixture(
        self, mixture: Mixture, breakpoints: Sequence[float] | None
    ) -> tuple[IntervalData, ...]:
        """Form the common refinement, retaining the original fractions."""
        if not self.connected:
            raise DatabaseNotConnectedError(
                'mixture_coefficients requires a connection'
            )
        mixture.validate()
        if (
            not math.isfinite(self.r_ref)
            or self.r_ref <= 0
            or self.r_ref != self.db.get_gas_constant_ref()
        ):
            raise CompositionError('inconsistent gas constant reference')
        parts: list[tuple[float, SpeciesData]] = []
        for sid, x in mixture.species:
            if x == 0:
                continue
            item = self.db.get_species_data(sid)
            if item is None:
                raise SpeciesNotFoundError(sid)
            if not item.intervals or item.phase not in ('gas', 'condensed'):
                raise CompositionError(f'missing intervals or phase for {item.name}')
            parts.append((x, item))
        if len({s.phase_detail or s.phase for _, s in parts}) != 1:
            raise CompositionError('incompatible component phases')
        low = max(min(i.temp_min for i in s.intervals) for _, s in parts)
        high = min(max(i.temp_max for i in s.intervals) for _, s in parts)
        if low >= high:
            raise CompositionError('no common temperature interval')
        grid = (
            (low, high) if breakpoints is None else tuple(float(v) for v in breakpoints)
        )
        if (
            len(grid) < 2
            or not all(math.isfinite(v) and v > 0 for v in grid)
            or any(a >= b for a, b in pairwise(grid))
        ):
            raise ValueError(
                'breakpoints must be finite, positive and strictly increasing'
            )
        if grid[0] < low or grid[-1] > high:
            raise ValueError('requested temperatures outside the common domain')
        cuts = set(grid)
        for _, item in parts:
            for i in item.intervals:
                if not 0 < i.temp_min < i.temp_max or not math.isfinite(i.temp_max):
                    raise CompositionError('invalid component interval')
                cuts.update(
                    t for t in (i.temp_min, i.temp_max) if grid[0] < t < grid[-1]
                )
            if item.phase == 'condensed':
                for event in self.phase_transitions(item.id):
                    if grid[0] < event.temperature < grid[-1] and (
                        event.kind != 'fit_boundary' or event.status != 'linked'
                    ):
                        raise CompositionError('physical or unverified phase boundary')
        result: list[IntervalData] = []
        for a, b in pairwise(sorted(cuts)):
            terms = []
            for x, item in parts:
                matches = [
                    i for i in item.intervals if i.temp_min <= a and b <= i.temp_max
                ]
                if len(matches) != 1:
                    raise CompositionError(f'gap or overlap for {item.name} at {a:g} K')
                terms.append((x, matches[0].coefficients))
            values = [
                math.fsum(x * getattr(c, f.name) for x, c in terms)
                for f in fields(NASACoefficients)
            ]
            if not all(math.isfinite(v) for v in values):
                raise CompositionError('non-finite mixture coefficient')
            coeffs = NASACoefficients(*values)
            if result and a not in grid and result[-1].coefficients == coeffs:
                result[-1] = replace(result[-1], temp_max=b)
            else:
                result.append(IntervalData(len(result) + 1, a, b, None, coeffs))
        return tuple(result)

    def ideal_gas_mixture_properties(
        self,
        mixture: Mixture,
        temperature: float,
        *,
        pressure: float = 100000.0,
    ) -> MixedProperties:
        """Return ideal gas properties at total pressure in Pa.

        Apply entropy of mixing and pressure corrections once, after
        evaluating reference properties for the unchanged composition.
        """
        if not self.connected:
            raise DatabaseNotConnectedError(
                'ideal gas evaluation requires a connection'
            )
        mixture.validate()
        if not math.isfinite(pressure) or pressure <= 0:
            raise ValueError('pressure must be finite and positive in Pa')
        if not math.isfinite(temperature) or temperature <= 0:
            raise ValueError('temperature must be finite and positive in K')
        for sid, x in mixture.species:
            if x == 0:
                continue
            info = self.db.get_species_info(sid)
            if info is None:
                raise SpeciesNotFoundError(sid)
            if info.phase != 'gas':
                raise CompositionError(f'{info.name} is not a gas')
        ref = self.mixture_properties(mixture, temperature)
        mixing = math.fsum(x * math.log(x) for _, x in mixture.species if x > 0)
        entropy = ref.s_molar - self.r_ref * (
            mixing + (math.log(pressure) - math.log(100000.0))
        )
        return replace(ref, s_molar=entropy, s_mass=entropy / ref.molar_mass)

    def mixture_properties(
        self,
        mixture: Mixture,
        temperature: float,
        *,
        strict: bool = True,
    ) -> MixedProperties:
        """Calculate properties of a mixture with a known composition.

        Entropy is the weighted standard-state mean without mixing or pressure.
        No chemical equilibrium is solved: the composition is an input, not a
        result. Properties are composed per mole of mixture by mole-fraction
        weighting of each component's properties, then converted to a mass
        basis with the mole-fraction-weighted mean molar mass (arithmetic
        mean, ``M = Σ xᵢ Mᵢ``). ``h_molar`` follows the NASA-9 convention
        (absolute H°(T), with H°(298.15 K) = ΔH°f).

        Args:
            mixture: Mixture of ``(species_id, mole_fraction)`` pairs.
            temperature: Temperature in Kelvin.
            strict: If True (default), raise on any component out of range.
                If False, out-of-range components are skipped and the
                remaining fractions renormalized (a warning is logged).

        Returns:
            MixedProperties with molar and mass based Cp/H/S and molar mass.

        Raises:
            DatabaseNotConnectedError: If not connected.
            CompositionError: If the composition is invalid.
            SpeciesNotFoundError: If a species id is not in the database.
            TemperatureOutOfRangeError: If ``strict`` and a component is out
                of range, or if every component is out of range.
        """
        if not self._connected:
            raise DatabaseNotConnectedError(
                'mixture_properties called without database connection'
            )

        mixture.validate()

        comps: list[tuple[float, ThermoProperties, float]] = []
        skipped: list[str] = []
        for species_id, fraction in mixture.species:
            if fraction == 0:
                continue
            info = self.db.get_species_info(species_id)
            if info is None:
                raise SpeciesNotFoundError(species_id)

            mw = info.molecular_weight
            if mw is None or mw <= 0:
                raise CompositionError(
                    f"species '{info.name}' (id {species_id}) has no valid "
                    'molecular weight'
                )

            try:
                props = self.calculate_properties(species_id, temperature)
            except TemperatureOutOfRangeError:
                if strict:
                    raise
                skipped.append(info.name)
                continue

            comps.append((fraction, props, mw / 1000.0))  # kg/mol

        if not comps:
            raise TemperatureOutOfRangeError(temperature, 'mixture', None)

        if skipped:
            total_x = sum(x for x, _, _ in comps)
            comps = [(x / total_x, p, m) for x, p, m in comps]
            logger.warning(
                'mixture_properties skipped out-of-range components %s at '
                '%.1f K and renormalized the remaining mole fractions',
                skipped,
                temperature,
            )

        molar_mass = sum(x * m for x, _, m in comps)
        cp_molar = sum(x * p.cp for x, p, _ in comps)
        h_molar = sum(x * p.h_relative for x, p, _ in comps)
        s_molar = sum(x * p.s for x, p, _ in comps)

        return MixedProperties(
            temperature=temperature,
            cp_molar=cp_molar,
            h_molar=h_molar,
            s_molar=s_molar,
            molar_mass=molar_mass,
            cp_mass=cp_molar / molar_mass,
            h_mass=h_molar / molar_mass,
            s_mass=s_molar / molar_mass,
        )

    @staticmethod
    def _select_interval(
        intervals: tuple[IntervalData, ...], temperature: float
    ) -> IntervalData | None:
        """Return the first interval covering ``temperature``, or None."""
        for interval in intervals:
            if interval.temp_min <= temperature <= interval.temp_max + 1e-9:
                return interval
        return None

    @staticmethod
    def _overall_bounds(
        intervals: tuple[IntervalData, ...],
    ) -> tuple[float, float] | None:
        """Return the overall [min, max] temperature covered by intervals."""
        if not intervals:
            return None
        return (
            min(interval.temp_min for interval in intervals),
            max(interval.temp_max for interval in intervals),
        )
