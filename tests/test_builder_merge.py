"""Regression tests for duplicate-species merging (porting guide Fix 4)."""

import argparse
import sqlite3
from importlib import resources
from pathlib import Path

import pytest

from pyglenn import ThermochemicalCalculator, ThermoDBBuilder, ThermoDBQuery
from pyglenn.cli import cmd_build

# ---------------------------------------------------------------------------
# Fixtures helpers
# ---------------------------------------------------------------------------


def _fortran_field(value: float) -> str:
    return f'{value:16.9E}'.replace('E', 'D')


def _species_block(name: str, t_min: float, t_max: float) -> str:
    """Minimal valid single-interval species block (name, [t_min, t_max])."""
    header = f'{name:<16}'.ljust(33) + 'reference comment'

    info = [' '] * 80
    info[0:2] = ' 1'
    info[3:9] = 'test  '
    info[50:52] = ' 0'
    info[52:65] = f'{28.0:13.7f}'
    info[65:80] = f'{0.0:15.3f}'
    general = ''.join(info)

    temp = f'{t_min:11.3f}{t_max:11.3f}7' + ' ' * 42 + f'{0.0:15.3f}'
    line1 = ''.join(_fortran_field(v) for v in (1.0, 2.0, 3.0, 4.0, 5.0))
    line2 = (
        _fortran_field(6.0)
        + _fortran_field(7.0)
        + ' ' * 16
        + _fortran_field(8.0)
        + _fortran_field(9.0)
    )
    return '\n'.join([header, general, temp, line1, line2])


def _build(tmp_path: Path, blocks: list[str], *, merge_duplicates: bool) -> Path:
    """Write a thermo.inp from blocks, build the DB and return its path."""
    inp = tmp_path / 'thermo.inp'
    db = tmp_path / 'thermo.db'
    inp.write_text(
        'THERMO\n  200.000    500.000   1500.000  6000.000\n' + '\n'.join(blocks)
    )
    builder = ThermoDBBuilder(str(inp), str(db))
    builder.connect()
    try:
        builder.create_tables()
        builder.parse_and_load(merge_duplicates=merge_duplicates)
    finally:
        builder.close()
    return db


def _intervals(db: Path, name: str) -> list[tuple[float, float]]:
    con = sqlite3.connect(db)
    try:
        return [
            (row[0], row[1])
            for row in con.execute(
                'SELECT ti.temp_min, ti.temp_max '
                'FROM temperature_intervals ti '
                'JOIN species s ON s.id = ti.species_id '
                'WHERE s.name = ? ORDER BY ti.interval_number',
                (name,),
            )
        ]
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_stray_coefficient_line_is_not_a_species(tmp_path: Path) -> None:
    """A coefficient line is never mistaken for a species header (Fix 1)."""
    with pytest.raises(ValueError, match='species header at line 3'):
        _build(
            tmp_path,
            [
                '-1.302004763D+06 5.407120940D+02-1.596697810D+00 1.23D+01',
                _species_block('O2', 200.0, 1000.0),
            ],
            merge_duplicates=False,
        )


def test_merge_disabled_keeps_first_record(tmp_path: Path) -> None:
    """Default (merge off): the repeated name is skipped, first record wins."""
    db = _build(
        tmp_path,
        [
            _species_block('Cr(cr)', 200.0, 1000.0),
            _species_block('Cr(cr)', 1000.0, 2000.0),
        ],
        merge_duplicates=False,
    )

    con = sqlite3.connect(db)
    try:
        assert con.execute('SELECT COUNT(*) FROM species').fetchone()[0] == 1
    finally:
        con.close()
    assert _intervals(db, 'Cr(cr)') == [(200.0, 1000.0)]


def test_merge_duplicates_contiguous(tmp_path: Path) -> None:
    """Merge on: contiguous repeated ranges become two intervals."""
    db = _build(
        tmp_path,
        [
            _species_block('Cr(cr)', 200.0, 1000.0),
            _species_block('Cr(cr)', 1000.0, 2000.0),
        ],
        merge_duplicates=True,
    )

    con = sqlite3.connect(db)
    try:
        assert con.execute('SELECT COUNT(*) FROM species').fetchone()[0] == 1
    finally:
        con.close()
    assert _intervals(db, 'Cr(cr)') == [(200.0, 1000.0), (1000.0, 2000.0)]


def test_merge_duplicates_identical_range(tmp_path: Path) -> None:
    """Merge on: an identical range is deduplicated."""
    db = _build(
        tmp_path,
        [
            _species_block('X', 200.0, 1000.0),
            _species_block('X', 200.0, 1000.0),
        ],
        merge_duplicates=True,
    )

    assert _intervals(db, 'X') == [(200.0, 1000.0)]


def test_merge_updates_num_intervals(tmp_path: Path) -> None:
    """After merging, species.num_intervals reflects the total row count."""
    db = _build(
        tmp_path,
        [
            _species_block('Cr(cr)', 200.0, 1000.0),
            _species_block('Cr(cr)', 1000.0, 2000.0),
        ],
        merge_duplicates=True,
    )

    con = sqlite3.connect(db)
    try:
        assert (
            con.execute(
                'SELECT num_intervals FROM species WHERE name = ?', ('Cr(cr)',)
            ).fetchone()[0]
            == 2
        )
    finally:
        con.close()


def test_bundled_rebuild_merge_recovers_intervals(tmp_path: Path) -> None:
    """Rebuilding the bundled thermo.inp with merging recovers 16 intervals."""
    inp = resources.files('pyglenn.data') / 'thermo.inp'
    db = tmp_path / 'thermo.db'

    builder = ThermoDBBuilder(str(inp), str(db))
    builder.connect()
    builder.create_tables()
    builder.parse_and_load(merge_duplicates=True)
    builder.close()

    con = sqlite3.connect(db)
    try:
        assert con.execute('SELECT COUNT(*) FROM species').fetchone()[0] == 2035
        assert (
            con.execute('SELECT COUNT(*) FROM temperature_intervals').fetchone()[0]
            == 3795
        )
        assert con.execute('SELECT COUNT(*) FROM coefficients').fetchone()[0] == 3795

        cr = con.execute(
            'SELECT temp_min, temp_max FROM temperature_intervals ti '
            'JOIN species s ON s.id = ti.species_id '
            'WHERE s.name = ? ORDER BY temp_min',
            ('Cr(cr)',),
        ).fetchall()
        assert len(cr) == 3
        assert cr[0][0] == pytest.approx(200.0)
        assert cr[-1][1] == pytest.approx(2130.0)
        assert con.execute(
            'SELECT COUNT(h_298_to_0) FROM temperature_intervals'
        ).fetchone() == (3795,)
    finally:
        con.close()


def test_bundled_reference_and_shared_boundary() -> None:
    with ThermochemicalCalculator() as calc:
        assert calc.r_ref == 8.314510
        species = calc.get_available_species('O2', exact_match=True)[0]
        lower = calc.db.get_species_for_temperature(species.id, 1000.0)
        upper = calc.db.get_species_for_temperature(species.id, 1000.001)
        assert lower is not None and lower.temp_max == 1000.0
        assert upper is not None and upper.temp_min == 1000.0
        assert calc.calculate_properties(species.id, 1000.0).cp == pytest.approx(
            calc.r_ref * calc.db.calculate_cp(lower.coefficients, 1000.0)
        )


def test_bundled_legacy_coverage() -> None:
    path = resources.files('pyglenn.data') / 'thermo.db'
    con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        assert con.execute(
            "SELECT value FROM metadata WHERE key='gas_constant_ref'"
        ).fetchone() == ('8.314510',)
        assert con.execute(
            'SELECT source, n_ref_points, COUNT(*) FROM species_uncertainty '
            'GROUP BY source, n_ref_points ORDER BY source'
        ).fetchall() == [('extrapolated', 0, 2017), ('nist-janaf', 16, 18)]
    finally:
        con.close()


@pytest.mark.parametrize(
    ('offset', 'replacement'),
    [(1, 'xx'), (2, '      0.000'), (3, '             NaN'), (4, '             inf')],
)
def test_invalid_load_preserves_previous_database(
    tmp_path: Path, offset: int, replacement: str
) -> None:
    db = _build(tmp_path, [_species_block('O2', 200, 1000)], merge_duplicates=True)
    inp = tmp_path / 'thermo.inp'
    broken = _species_block('Bad', 200, 1000).splitlines()
    broken[offset] = replacement + broken[offset][len(replacement) :]
    inp.write_text(
        'THERMO\n200 1000 6000 20000\n! comment\n'
        + _species_block('O2', 1000, 6000)
        + '\n'
        + '\n'.join(broken)
    )
    builder = ThermoDBBuilder(str(inp), str(db))
    builder.connect()
    try:
        assert builder.conn is not None
        before = list(builder.conn.iterdump())
        with pytest.raises(ValueError, match=f'line {9 + offset}'):
            builder.parse_and_load(merge_duplicates=True)
        assert not builder.conn.in_transaction
        assert list(builder.conn.iterdump()) == before
    finally:
        builder.close()


def test_valid_reference_only_reactant_has_no_polynomial(tmp_path: Path) -> None:
    header, info, *_ = _species_block('RP-1', 200, 1000).splitlines()
    reference = '\n'.join([header, ' 0' + info[2:], '    298.150      0.0000'])
    db = _build(
        tmp_path,
        ['END PRODUCTS', reference, _species_block('Air', 200, 1000), 'END REACTANTS'],
        merge_duplicates=True,
    )
    assert _intervals(db, 'RP-1') == []
    assert _intervals(db, 'Air') == [(200, 1000)]


def test_cli_matches_bundled_polynomials_on_reimport(tmp_path: Path) -> None:
    data = resources.files('pyglenn.data')
    db = tmp_path / 'cli.db'
    args = argparse.Namespace(input=str(data / 'thermo.inp'), output=str(db))
    query = """
        SELECT s.name, s.num_intervals, t.interval_number, t.temp_min, t.temp_max,
               c.a1, c.a2, c.a3, c.a4, c.a5, c.a6, c.a7, c.b1, c.b2
        FROM species s JOIN temperature_intervals t ON t.species_id = s.id
        JOIN coefficients c ON c.interval_id = t.id
        ORDER BY s.name, t.interval_number
    """
    original = sqlite3.connect(f'file:{data / "thermo.db"}?mode=ro', uri=True)
    try:
        expected = original.execute(query).fetchall()
    finally:
        original.close()
    for _ in range(2):
        cmd_build(args)
        con = sqlite3.connect(db)
        try:
            assert con.execute(query).fetchall() == expected
            assert con.execute(
                'SELECT total_species, (SELECT COUNT(*) FROM species) '
                'FROM file_metadata'
            ).fetchall() == [(2035, 2035)]
            assert con.execute('PRAGMA foreign_key_check').fetchall() == []
        finally:
            con.close()


@pytest.mark.parametrize(
    ('text', 'line'),
    [
        ('', 1),
        ('THERMO\n200 nan 1000 6000', 2),
        ('THERMO\n200 500 1500 6000\nO2', 4),
        (
            'THERMO\n200 500 1500 6000\n'
            + _species_block('O2', 200, 1000).replace(' 1 test', ' 0 test'),
            5,
        ),
    ],
)
def test_cli_rejects_invalid_input(
    tmp_path: Path, text: str, line: int, capsys: pytest.CaptureFixture[str]
) -> None:
    inp = tmp_path / 'invalid.inp'
    inp.write_text(text)
    args = argparse.Namespace(input=str(inp), output=str(tmp_path / 'out.db'))
    with pytest.raises(SystemExit, match=f'line {line}'):
        cmd_build(args)
    assert '[SUCCESS]' not in capsys.readouterr().out


def test_fixed_width_enthalpy_increment() -> None:
    row = '    298.150   1000.0007'.ljust(65) + f'{6197.428:15.3f}'
    assert len(row) == 80
    assert ThermoDBBuilder.parse_temp_interval_record(row)['h_298_to_0'] == 6197.428


@pytest.mark.parametrize(
    ('row', 'start', 'value'),
    [
        (2, 23, ' -3.0'),
        (2, 65, '            nan'),
        (3, 80, '1'),
        (4, 32, _fortran_field(1.0)),
    ],
)
def test_incompatible_fixed_width_fields(
    tmp_path: Path, row: int, start: int, value: str
) -> None:
    lines = _species_block('X', 200, 1000).splitlines()
    lines[row] = lines[row][:start] + value + lines[row][start + len(value) :]
    with pytest.raises(ValueError, match=f'line {3 + row}'):
        _build(tmp_path, ['\n'.join(lines)], merge_duplicates=True)


def test_phase_schema_migration_is_explicit_and_atomic(tmp_path: Path) -> None:
    path = tmp_path / 'legacy.db'
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE species(id INTEGER PRIMARY KEY)')
    conn.execute('INSERT INTO species VALUES(12)')
    conn.execute('CREATE VIEW phase_records AS SELECT id FROM species')
    conn.commit()
    conn.close()
    query = ThermoDBQuery(str(path))
    assert query.connect(auto_migrate=False)
    try:
        assert query.conn is not None
        sql = query.conn.execute
        with pytest.raises(sqlite3.OperationalError):
            query.migrate_phase_schema()
        assert (
            sql("SELECT name FROM sqlite_master WHERE name='phase_schema'").fetchone()
            is None
        )
        sql('DROP VIEW phase_records')
        query.migrate_phase_schema()
        query.migrate_phase_schema()
        assert sql('SELECT version FROM phase_schema').fetchone()[0] == 1
        assert sql('SELECT id FROM species').fetchone()[0] == 12
        assert sql('SELECT COUNT(*) FROM phase_records').fetchone()[0] == 0
    finally:
        query.close()


def test_phase_provenance_and_links_survive_reimport() -> None:
    source = resources.files('pyglenn.data') / 'thermo.inp'
    builder = ThermoDBBuilder(str(source), ':memory:')
    builder.connect()
    try:
        builder.create_tables()
        assert builder.conn is not None
        sql = builder.conn.execute
        builder.parse_and_load(merge_duplicates=True)
        rows = sql(
            'SELECT id,dataset,source_line FROM phase_records ORDER BY id'
        ).fetchall()
        assert len(rows) == 2085
        assert sql(
            'SELECT COUNT(*) FROM phase_records WHERE species_id IS NULL'
        ).fetchone() == (39,)
        assert sql('SELECT COUNT(interval_id) FROM phase_intervals').fetchone() == (
            3795,
        )
        assert sql(
            "SELECT COUNT(*) FROM phase_transitions WHERE kind='first_order'"
        ).fetchone() == (24,)
        cr = sql(
            'SELECT id,raw_record FROM phase_records '
            "WHERE name='Cr(cr)' ORDER BY source_line"
        ).fetchall()
        assert (
            len(cr) == 2 and 'Below lambda' in cr[0][1] and 'Above lambda' in cr[1][1]
        )
        sql(
            "INSERT INTO coefficient_covariances VALUES (?,1,'test','a3','1','[[0]]')",
            (cr[0][0],),
        )
        builder.conn.commit()
        builder.parse_and_load(merge_duplicates=True)
        assert (
            sql(
                'SELECT id,dataset,source_line FROM phase_records ORDER BY id'
            ).fetchall()
            == rows
        )
        assert sql('SELECT record_id FROM coefficient_covariances').fetchone() == (
            cr[0][0],
        )
        assert sql('PRAGMA foreign_key_check').fetchall() == []
    finally:
        builder.close()
