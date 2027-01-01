#!/usr/bin/env python3
"""Tests for historical comparisons, discrepancies and UQ-1 propagation."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest

from pyglenn import (
    DatabaseNotConnectedError,
    SpeciesNotFoundError,
    TemperatureOutOfRangeError,
    ThermochemicalCalculator,
    ThermoDBQuery,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def db_path() -> Generator[Path, None, None]:
    """Create a temporary database with a minimal but complete schema."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        path = Path(f.name)

    conn = sqlite3.connect(str(path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE species (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            formula TEXT,
            comments TEXT,
            reference_code TEXT,
            phase TEXT CHECK(phase IN ('gas', 'condensed')),
            phase_detail TEXT CHECK(phase_detail IN ('gas', 'liquid', 'solid')),
            molecular_weight REAL,
            heat_of_formation_298K REAL,
            num_intervals INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE temperature_intervals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            species_id INTEGER NOT NULL,
            interval_number INTEGER NOT NULL,
            temp_min REAL NOT NULL,
            temp_max REAL NOT NULL,
            h_298_to_0 REAL,
            FOREIGN KEY (species_id) REFERENCES species(id) ON DELETE CASCADE,
            UNIQUE(species_id, interval_number)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE coefficients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            interval_id INTEGER NOT NULL UNIQUE,
            a1 REAL, a2 REAL, a3 REAL, a4 REAL, a5 REAL,
            a6 REAL, a7 REAL, b1 REAL, b2 REAL,
            FOREIGN KEY (interval_id)
                REFERENCES temperature_intervals(id) ON DELETE CASCADE
        )
        """
    )
    cur.execute(
        'INSERT INTO species (name, phase, phase_detail, num_intervals) '
        "VALUES ('CH4', 'gas', 'gas', 2)"
    )
    cur.execute(
        'INSERT INTO species (name, phase, phase_detail, num_intervals) '
        "VALUES ('Ar', 'gas', 'gas', 1)"
    )
    cur.execute(
        'INSERT INTO temperature_intervals '
        '(species_id, interval_number, temp_min, temp_max) '
        'VALUES (1, 1, 200.0, 1000.0)'
    )
    cur.execute(
        'INSERT INTO temperature_intervals '
        '(species_id, interval_number, temp_min, temp_max) '
        'VALUES (1, 2, 1000.0, 6000.0)'
    )
    cur.execute(
        'INSERT INTO temperature_intervals '
        '(species_id, interval_number, temp_min, temp_max) '
        'VALUES (2, 1, 200.0, 6000.0)'
    )
    for interval_id in (1, 2, 3):
        cur.execute(
            'INSERT INTO coefficients '
            '(interval_id, a1, a2, a3, a4, a5, a6, a7, b1, b2) '
            'VALUES (?, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0)',
            (interval_id,),
        )
    conn.commit()
    conn.close()

    yield path
    path.unlink(missing_ok=True)


def _envelope(source: str, bias: float = 0.0) -> dict[str, object]:
    return {
        'species_id': 1,
        'cp_rel_bias': bias,
        'cp_rel_2sigma': 27.6,
        'h_rel_bias': bias,
        'h_rel_2sigma': 13.5,
        's_abs_2sigma': 17.3,
        'n_ref_points': 16 if source == 'nist-janaf' else 0,
        'source': source,
    }


# ---------------------------------------------------------------------------
# Database-level tests
# ---------------------------------------------------------------------------


def test_migrate_populate_get_roundtrip(db_path: Path) -> None:
    query = ThermoDBQuery(str(db_path))
    assert query.connect()
    try:
        assert query.get_uncertainty(1) is None  # table absent -> None

        query.migrate_uncertainty()
        extrapolated = _envelope('extrapolated')
        extrapolated['species_id'] = 2
        assert (
            query.populate_uncertainty(
                [_envelope('nist-janaf', bias=8.82), extrapolated]
            )
            == 2
        )

        row = query.get_uncertainty(1)
        assert row is not None
        assert row['source'] == 'nist-janaf'
        assert row['cp_rel_bias'] == pytest.approx(8.82)
        assert query.get_uncertainty(9999) is None
    finally:
        query.close()


def test_invalid_source_rejected(db_path: Path) -> None:
    query = ThermoDBQuery(str(db_path))
    assert query.connect()
    try:
        query.migrate_uncertainty()
        with pytest.raises(sqlite3.IntegrityError):
            query.populate_uncertainty([_envelope('bogus')])
    finally:
        query.close()


def test_validate_detects_orphan_uncertainty(db_path: Path) -> None:
    query = ThermoDBQuery(str(db_path))
    assert query.connect()
    try:
        query.migrate_uncertainty()
        orphan = _envelope('nist-janaf')
        orphan['species_id'] = 9999
        query.populate_uncertainty([orphan])

        report = query.validate_database()
        assert not report['valid']
        assert any('missing species' in e for e in report['errors'])
    finally:
        query.close()


# ---------------------------------------------------------------------------
# Calculator API tests
# ---------------------------------------------------------------------------


def test_calculator_uncertainty_validated_and_extrapolated(db_path: Path) -> None:
    with ThermochemicalCalculator(db_file=str(db_path)) as calc:
        calc.db.migrate_uncertainty()
        calc.db.populate_uncertainty(
            [
                _envelope('nist-janaf', bias=8.82),
                {
                    'species_id': 2,
                    'cp_rel_bias': 0.0,
                    'cp_rel_2sigma': 9.07,
                    'h_rel_bias': 0.0,
                    'h_rel_2sigma': 4.3,
                    's_abs_2sigma': 5.1,
                    'n_ref_points': 0,
                    'source': 'extrapolated',
                },
            ]
        )

        ch4 = calc.uncertainty(1, 1000.0)
        assert ch4 is not None
        assert ch4['source'] == 'nist-janaf'
        assert ch4['cp_rel_bias'] == pytest.approx(8.82)
        assert ch4['n_ref_points'] == 16

        ar = calc.uncertainty(2, 1000.0)
        assert ar is not None
        assert ar['source'] == 'extrapolated'
        assert ar['cp_rel_bias'] == 0.0


def test_calculator_uncertainty_none_when_unpopulated(db_path: Path) -> None:
    with ThermochemicalCalculator(db_file=str(db_path)) as calc:
        assert calc.uncertainty(1, 1000.0) is None


def test_calculator_uncertainty_out_of_range(db_path: Path) -> None:
    with ThermochemicalCalculator(db_file=str(db_path)) as calc:
        calc.db.migrate_uncertainty()
        calc.db.populate_uncertainty([_envelope('nist-janaf')])
        with pytest.raises(TemperatureOutOfRangeError):
            calc.uncertainty(1, 50.0)


def test_calculator_uncertainty_species_not_found(db_path: Path) -> None:
    calc = ThermochemicalCalculator(db_file=str(db_path))
    calc.connect()
    try:
        with pytest.raises(SpeciesNotFoundError):
            calc.uncertainty(9999, 1000.0)
    finally:
        calc.close()


def test_calculator_uncertainty_requires_connection(db_path: Path) -> None:
    calc = ThermochemicalCalculator(db_file=str(db_path))
    with pytest.raises(DatabaseNotConnectedError):
        calc.uncertainty(1, 1000.0)


def test_discrepancy_domain(tmp_path: Path) -> None:
    import shutil

    from pyglenn import __file__ as package
    from scripts.populate_uncertainty import main

    path = tmp_path / 'test.db'
    shutil.copy(Path(package).parent / 'data' / 'thermo.db', path)
    assert main(['--db', str(path)]) == 0
    with ThermochemicalCalculator(str(path)) as calc:

        def sid(name: str) -> int:
            return calc.get_available_species(name, exact_match=True)[0].id

        i = sid('CO2')
        a = calc.discrepancy(i, 1000)
        b = calc.discrepancy(i, 1500)
        p = calc.calculate_properties(i, 1000)
        assert a.source and 'NIST' in a.source and a.delta_cp != b.delta_cp
        assert a.delta_cp == pytest.approx(
            p.cp - (24.99735 + 55.18696 - 33.69137 + 7.948387 - 0.136638)
        )
        assert a.delta_h == pytest.approx(
            p.h_relative
            - calc.calculate_properties(i, 298.15).h_relative
            - 1000
            * (
                24.99735
                + 55.18696 / 2
                - 33.69137 / 3
                + 7.948387 / 4
                + 0.136638
                - 403.6075
                + 393.5224
            ),
            abs=1,
        )
        assert a.delta_s == pytest.approx(
            p.s - (55.18696 - 33.69137 / 2 + 7.948387 / 3 + 0.136638 / 2 + 228.2431)
        )
        assert calc.discrepancy(i, 1200).reference_interval == (298, 1200)
        assert calc.discrepancy(sid('H2O'), 499).reason
        assert calc.discrepancy(sid('He'), 500).status == 'unavailable'


def test_joint_moments(db_path: Path) -> None:
    import numpy as np

    from pyglenn import CoefficientModel

    v = np.array([0, 0, 1, 0, 0, 0, 0, 2, -1])
    with ThermochemicalCalculator(str(db_path)) as calc:
        with pytest.warns(DeprecationWarning):
            assert calc.uncertainty(1, 500) is None
        assert calc.uncertainty(1, 500, model=None).reason
        m = CoefficientModel(np.outer(v, v), 'synthetic')
        result = calc.uncertainty(1, 500, model=m)
        assert result.origin == 'external'
        w = calc.r_ref * np.array([1, 502, np.log(500) - 1])
        np.testing.assert_allclose(result.covariance, np.outer(w, w))
        assert result.std == pytest.approx(abs(w))
        for bad in [
            np.eye(8),
            -np.eye(9),
            np.triu(np.ones((9, 9))),
            np.full((9, 9), np.inf),
            2 * np.ones((9, 9)) - np.eye(9),
        ]:
            with pytest.raises(ValueError):
                CoefficientModel(bad, 'bad')
        with pytest.raises(ValueError):
            CoefficientModel(np.eye(9), 'bad', units=('SI',))
        with pytest.raises(ValueError):
            CoefficientModel(np.eye(9), 'bad', parameter_order=('a2',))


def test_seeded_normal_basis_invariance(
    db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import numpy as np

    from pyglenn import CoefficientModel, MonteCarloConfig

    # Eight equal eigenvalues on the correlation scale, with unequal units.
    v = np.array([100, 1, 0.01, 1e-5, 1e-8, 1e-11, 1e-14, 10, 0.01])
    cov = np.outer(v, v) + np.diag(v**2)
    model = CoefficientModel(cov, 'synthetic', distribution='normal')
    factor = model._factor()
    np.testing.assert_allclose(factor @ factor.T, cov, rtol=1e-12)
    root = factor / np.sqrt(cov.diagonal())[:, None]
    np.testing.assert_allclose(root, root.T, atol=1e-14)
    assert np.linalg.eigvalsh(root).min() > 0

    eigh = np.linalg.eigh

    def rotated_eigh(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        values, vectors = eigh(matrix)
        np.testing.assert_allclose(values[:8], 0.5, atol=1e-14)
        vectors[:, :2] = vectors[:, :2] @ np.array([[0.6, -0.8], [0.8, 0.6]])
        vectors[:, -1] *= -1
        return values, vectors

    config = MonteCarloConfig(20261222, 512)
    with ThermochemicalCalculator(str(db_path)) as calc:
        first = calc.uncertainty(1, 500, model=model, monte_carlo=config)
        monkeypatch.setattr(np.linalg, 'eigh', rotated_eigh)
        np.testing.assert_allclose(model._factor(), factor, rtol=1e-12)
        second = calc.uncertainty(1, 500, model=model, monte_carlo=config)
    assert first.monte_carlo and second.monte_carlo
    for key, estimate in first.monte_carlo.estimates:
        np.testing.assert_allclose(
            dict(second.monte_carlo.estimates)[key], estimate, rtol=1e-12
        )


def test_mc_budgets(db_path: Path) -> None:
    import numpy as np

    from pyglenn import CoefficientModel, MonteCarloConfig

    a = np.zeros((9, 9))
    a[2, 2] = 1
    model = CoefficientModel(a, 'pilot', distribution='normal')
    with ThermochemicalCalculator(str(db_path)) as calc:
        cfg = MonteCarloConfig(42, 10001, quantiles=(0.5,))
        p = calc.uncertainty(1, 500, model=model, monte_carlo=cfg)
        mc = p.monte_carlo
        assert mc and mc.converged is None and mc.batches == 10
        assert mc == calc.uncertainty(1, 500, model=model, monte_carlo=cfg).monte_carlo
        assert dict(mc.estimates)['std'] == pytest.approx(p.std, rel=0.025)
        assert dict(mc.estimates)['q0.5'] == pytest.approx(p.mean, abs=150)
        for tol, expected, n in [(1e9, True, 100), (0, False, 233)]:
            cfg = MonteCarloConfig(
                41,
                233,
                batch_size=50,
                min_samples=99,
                targets=(('mean', tol, 0), ('std', tol, 0)),
            )
            mc = calc.uncertainty(1, 500, model=model, monte_carlo=cfg).monte_carlo
            assert mc and mc.converged is expected and mc.samples_per_replicate == n
            assert min(dict(mc.standard_errors)['mean']) > 0
        with pytest.raises(ValueError):
            calc.uncertainty(
                1, 500, model=CoefficientModel(a, 'pilot'), monte_carlo=cfg
            )
        custom = CoefficientModel(
            a, 'binary', sampler=lambda rng, n: rng.choice([-1, 1], (n, 1)) * a[2]
        )
        mc = calc.uncertainty(1, 500, model=custom, monte_carlo=cfg).monte_carlo
        assert mc and mc.distribution == 'custom'


def test_bundled_covariance_lookup(tmp_path: Path) -> None:
    import json
    import shutil

    import numpy as np

    from pyglenn import CoefficientModel
    from pyglenn import __file__ as package

    path = tmp_path / 'uq.db'
    shutil.copy(Path(package).parent / 'data' / 'thermo.db', path)
    with ThermochemicalCalculator(str(path)) as calc:
        i = calc.get_available_species('O2', exact_match=True)[0].id
        assert calc.discrepancy(i, 500).status == 'available'
        assert calc.uncertainty(i, 500, model=None).reason
        conn = calc.db.conn
        assert conn
        m = CoefficientModel(np.eye(9), 'test')
        conn.execute(
            """INSERT INTO coefficient_covariances
            SELECT record_id,ordinal,?,?,?,? FROM phase_intervals i
            JOIN temperature_intervals t ON i.interval_id=t.id
            WHERE t.species_id=? AND t.interval_number=1""",
            (
                m.source,
                json.dumps(m.parameter_order),
                json.dumps(m.units),
                json.dumps(m.covariance),
                i,
            ),
        )
        result = calc.uncertainty(i, 500, model=None)
        assert result.origin == 'database' and result.source == 'test'
        assert result.std == calc.uncertainty(i, 500, model=m).std
        assert calc.uncertainty(i, 2000, model=None).reason
        conn.execute("UPDATE coefficient_covariances SET units='[]'")
        assert calc.uncertainty(i, 500, model=None).reason


def test_seven_gas_audit_uses_species_enthalpy_anchor() -> None:
    import runpy

    script = Path(__file__).resolve().parents[1] / 'docs/audit/audit_code.py'
    rows = runpy.run_path(str(script))['collect_data']()
    assert set(rows) == {'CO', 'CO2', 'H2O', 'N2', 'O2', 'NH3', 'SO2'}
    assert rows['NH3'][300]['pyglenn']['dh_298'] == pytest.approx(65.96048, abs=1e-5)
    with ThermochemicalCalculator() as calc:
        for name, data in rows.items():
            sid = calc.get_available_species(name, exact_match=True)[0].id
            assert sorted(data) == list(range(500 if name == 'H2O' else 300, 3001, 50))
            for t, pair in data.items():
                d = calc.discrepancy(sid, t)
                for key, delta in [
                    ('cp', d.delta_cp),
                    ('dh_298', d.delta_h),
                    ('s', d.delta_s),
                ]:
                    assert pair['pyglenn'][key] - pair['nist'][key] == pytest.approx(
                        delta, abs=1e-8, rel=0
                    )
