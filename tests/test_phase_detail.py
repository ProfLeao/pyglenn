#!/usr/bin/env python3
"""Tests for FI-1: ``phase_detail`` (gas/liquid/solid granularity)."""

from __future__ import annotations

import sqlite3
import tempfile
from dataclasses import FrozenInstanceError
from importlib import resources
from pathlib import Path

import pytest

from pyglenn import (
    DatabaseNotConnectedError,
    PhaseRecord,
    PhaseTransition,
    SpeciesNotFoundError,
    ThermochemicalCalculator,
    ThermoDBBuilder,
    ThermoDBQuery,
)


def test_classify_phase_detail() -> None:
    classify = ThermoDBBuilder.classify_phase_detail
    assert classify('CH4', '0') == 'gas'
    assert classify('Fe(a)', '1') == 'solid'
    assert classify('Ag(L)', '2') == 'liquid'
    assert classify('SiO2(b-crt)', '3') == 'solid'
    # embedded "(L)" marker (liquid fuels named with the formula)
    assert classify('C2H2(L),acetyle', '1') == 'liquid'


def test_phase_detail_partitions_bundled_db() -> None:
    """The three phase_detail values must partition the bundled dataset."""
    with ThermochemicalCalculator() as calc:
        gas = len(calc.get_available_species(phase_detail='gas'))
        liquid = len(calc.get_available_species(phase_detail='liquid'))
        solid = len(calc.get_available_species(phase_detail='solid'))
        total = len(calc.get_available_species())

        assert (gas, liquid, solid) == (1266, 296, 473)
        assert gas + liquid + solid == total


def test_find_species_phase_detail_filter() -> None:
    with ThermochemicalCalculator() as calc:
        liquids = calc.get_available_species('SiO2', phase_detail='liquid')
        solids = calc.get_available_species('SiO2', phase_detail='solid')
        assert all(s.phase_detail == 'liquid' for s in liquids)
        assert all(s.phase_detail == 'solid' for s in solids)
        assert any(s.name == 'SiO2(L)' for s in liquids)


def test_validate_flags_null_phase_detail() -> None:
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        path = Path(f.name)
    conn = sqlite3.connect(str(path))
    conn.execute(
        'CREATE TABLE species (id INTEGER PRIMARY KEY, name TEXT, phase TEXT, '
        'phase_detail TEXT, molecular_weight REAL, num_intervals INTEGER)'
    )
    conn.execute(
        'CREATE TABLE temperature_intervals (id INTEGER PRIMARY KEY, '
        'species_id INTEGER, interval_number INTEGER, temp_min REAL, '
        'temp_max REAL, h_298_to_0 REAL)'
    )
    conn.execute(
        'CREATE TABLE coefficients (id INTEGER PRIMARY KEY, interval_id INTEGER, '
        'a1 REAL, a2 REAL, a3 REAL, a4 REAL, a5 REAL, a6 REAL, a7 REAL, '
        'b1 REAL, b2 REAL)'
    )
    conn.execute("INSERT INTO species VALUES (1, 'X', 'condensed', NULL, 10.0, 0)")
    conn.commit()
    conn.close()

    query = ThermoDBQuery(str(path))
    assert query.connect()
    try:
        report = query.validate_database()
        assert not report['valid']
        assert any('NULL phase_detail' in e for e in report['errors'])
    finally:
        query.close()
    path.unlink(missing_ok=True)


def test_phase_records_legacy_fallback(tmp_path: Path) -> None:
    path = tmp_path / 'legacy.db'
    path.write_bytes((resources.files('pyglenn.data') / 'thermo.db').read_bytes())
    conn = sqlite3.connect(path)
    conn.execute('DROP TABLE IF EXISTS phase_schema')
    conn.close()
    calc = ThermochemicalCalculator(str(path))
    with pytest.raises(DatabaseNotConnectedError):
        calc.phase_records(1)
    with calc:
        with pytest.raises(SpeciesNotFoundError):
            calc.phase_transitions(-1)
        sid = calc.get_available_species('Cr(cr)', exact_match=True)[0].id
        (record,) = calc.phase_records(sid)
        assert record.record_id is None and record.status == 'insufficient_evidence'
        boundaries = calc.phase_transitions(sid)
        assert boundaries and all(b.gibbs_residual is None for b in boundaries)
        assert all(b.kind == 'undetermined' for b in boundaries)


def test_distinct_source_records_and_coexistence(tmp_path: Path) -> None:
    path = tmp_path / 'phases.db'
    builder = ThermoDBBuilder(
        str(resources.files('pyglenn.data') / 'thermo.inp'), str(path)
    )
    builder.connect()
    try:
        builder.create_tables()
        builder.parse_and_load(merge_duplicates=True)
    finally:
        builder.close()
    with ThermochemicalCalculator(str(path)) as calc:

        def sid(name: str) -> int:
            return calc.get_available_species(name, exact_match=True)[0].id

        a, b = calc.phase_records(sid('Cr(cr)'))
        assert isinstance(a, PhaseRecord) and a.record_id != b.record_id
        assert a.phase_code == 1 and b.phase_code == 2
        with pytest.raises(FrozenInstanceError):
            a.phase_code = 42
        events = calc.phase_transitions(a.species_id)
        assert [e.kind for e in events] == [
            'undetermined',
            'fit_boundary',
            'first_order',
        ]
        assert events[0].temperature == 311.5 and events[0].gibbs_residual is None
        assert events[1].lower_id == events[1].upper_id
        melt = events[2]
        assert isinstance(melt, PhaseTransition) and melt.status == 'evaluated'
        assert melt.lower_id == b.record_id and melt.pressure_pa == 101325
        assert melt.temperature == 2130 and melt.evidence
        assert melt == calc.phase_transitions(sid('Cr(L)'))[0]
        left = calc.calculate_properties(sid('Cr(cr)'), 2130)
        right = calc.calculate_properties(sid('Cr(L)'), 2130)
        assert melt.delta_h == pytest.approx(right.h_relative - left.h_relative)
        assert melt.delta_s == pytest.approx(right.s - left.s)
        assert melt.gibbs_residual == pytest.approx(
            right.h_relative - left.h_relative - 2130 * (right.s - left.s), abs=1e-8
        )
        assert calc.db.conn is not None
        calc.db.conn.execute('UPDATE phase_transitions SET pressure_pa=NULL')
        missing = calc.phase_transitions(a.species_id)[-1]
        assert missing.status == 'insufficient_evidence' and missing.delta_h is None
