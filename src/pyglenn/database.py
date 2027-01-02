#!/usr/bin/env python3
"""
Database query interface for thermochemical data.
Provides SQLite access, species lookup, and NASA polynomial calculations.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .models import (
    CoefficientModel,
    DatabaseStats,
    IntervalData,
    NASACoefficients,
    SpeciesData,
    SpeciesInfo,
)

logger = logging.getLogger(__name__)

# Gas constants in J/(mol·K).  The bundled NASA Glenn/CEA polynomials were
# fitted with R_GLENN; R remains a compatibility alias for the universal value.
R_UNIVERSAL: float = 8.31446261815324  # CODATA 2018/2022
R_GLENN: float = 8.314510  # NASA Glenn/CEA thermo.inp, CODATA 1986
R: float = R_UNIVERSAL

GAS_CONSTANT_REF_KEY = 'gas_constant_ref'
GAS_CONSTANT_REF_SOURCE_KEY = 'gas_constant_ref_source'
GAS_CONSTANT_REF_VALUE = '8.314510'  # canonical text form of R_GLENN
R_GLENN_SOURCE = 'NASA Glenn/CEA thermo.inp (CODATA 1986)'


def _migrate_phase_schema(conn: sqlite3.Connection) -> None:
    """Add provenance without rewriting legacy species or assigning guessed links."""
    conn.execute('SAVEPOINT phase_schema')
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS phase_schema (
            id INTEGER PRIMARY KEY CHECK(id = 1), version INTEGER NOT NULL
        )""")
        conn.execute('INSERT OR IGNORE INTO phase_schema VALUES (1, 1)')
        if (
            conn.execute('SELECT version FROM phase_schema WHERE id=1').fetchone()[0]
            != 1
        ):
            raise ValueError('Unsupported phase schema version')
        conn.execute("""CREATE TABLE IF NOT EXISTS phase_records (
            id INTEGER PRIMARY KEY, species_id INTEGER REFERENCES species(id),
            dataset TEXT NOT NULL, source_line INTEGER NOT NULL,
            name TEXT NOT NULL, phase_code INTEGER NOT NULL, phase_detail TEXT,
            composition TEXT NOT NULL, reference_code TEXT NOT NULL,
            comments TEXT NOT NULL, raw_record TEXT NOT NULL,
            UNIQUE(dataset, source_line)
        )""")
        conn.execute("""CREATE INDEX IF NOT EXISTS records_by_species
                        ON phase_records(species_id)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS phase_intervals (
            record_id INTEGER NOT NULL REFERENCES phase_records(id),
            ordinal INTEGER NOT NULL,
            interval_id INTEGER REFERENCES temperature_intervals(id),
            temp_min REAL NOT NULL, temp_max REAL NOT NULL,
            PRIMARY KEY(record_id, ordinal), CHECK(temp_min < temp_max)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS phase_transitions (
            lower_id INTEGER NOT NULL REFERENCES phase_records(id),
            upper_id INTEGER NOT NULL REFERENCES phase_records(id),
            temperature REAL NOT NULL CHECK(temperature > 0),
            pressure_pa REAL CHECK(pressure_pa > 0),
            kind TEXT NOT NULL, evidence TEXT,
            PRIMARY KEY(lower_id, upper_id, temperature),
            CHECK(lower_id != upper_id)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS coefficient_covariances (
            record_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
            source TEXT NOT NULL, parameter_order TEXT NOT NULL,
            units TEXT NOT NULL, matrix_json TEXT NOT NULL,
            PRIMARY KEY(record_id, ordinal, source),
            FOREIGN KEY(record_id, ordinal)
                REFERENCES phase_intervals(record_id, ordinal)
        )""")
    except BaseException:
        conn.execute('ROLLBACK TO phase_schema')
        raise
    finally:
        conn.execute('RELEASE phase_schema')


class ThermoDBQuery:
    """Class for querying thermochemical database."""

    def __init__(self, db_file: str = 'thermo.db') -> None:
        self.db_file: Path = Path(db_file)
        self.conn: sqlite3.Connection | None = None
        self.cursor: sqlite3.Cursor | None = None

    def connect(self, *, auto_migrate: bool = True) -> bool:
        """Connect to database.

        Args:
            auto_migrate: If True (default), add canonical dataset metadata
                to legacy databases automatically (see D3).

        Returns:
            True if connection succeeded, False otherwise.
        """
        if not self.db_file.exists():
            logger.error('Database file not found: %s', self.db_file)
            return False

        self.conn = sqlite3.connect(str(self.db_file))
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        if auto_migrate:
            self._auto_migrate_metadata()
        return True

    def close(self) -> None:
        """Close connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
            self.cursor = None

    # ------------------------------------------------------------------
    # Dataset metadata
    # ------------------------------------------------------------------
    def _metadata_table_exists(self) -> bool:
        """Return whether this database has the additive metadata table."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            ('metadata',),
        )
        return self.cursor.fetchone() is not None

    def _auto_migrate_metadata(self) -> None:
        """Add canonical metadata to legacy databases on connect (D3).

        Only the additive ``metadata`` table is written. Read-only databases
        (or any migration failure) degrade to the documented fallback without
        raising.
        """
        if self.cursor is None or self.conn is None:
            return
        if self._metadata_table_exists():
            return
        try:
            self.migrate_metadata()
            logger.info('migrated legacy database metadata on connect')
        except sqlite3.OperationalError as exc:
            logger.warning('could not auto-migrate metadata: %s', exc)

    def get_gas_constant_ref(self) -> float:
        """Return the dataset gas constant, with a safe legacy fallback.

        Legacy databases without valid metadata retain the historic universal
        constant. Database errors are deliberately allowed to propagate instead
        of being mistaken for a legacy-database condition.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        if not self._metadata_table_exists():
            logger.warning(
                "database has no 'metadata' table; falling back to R_UNIVERSAL"
            )
            return R_UNIVERSAL

        self.cursor.execute(
            'SELECT value FROM metadata WHERE key = ?', (GAS_CONSTANT_REF_KEY,)
        )
        row = self.cursor.fetchone()
        if row is None:
            logger.warning(
                "metadata key 'gas_constant_ref' not found; falling back to R_UNIVERSAL"
            )
            return R_UNIVERSAL

        try:
            r_ref = float(row[0])
        except (TypeError, ValueError):
            logger.warning(
                "metadata key 'gas_constant_ref' is invalid; "
                'falling back to R_UNIVERSAL'
            )
            return R_UNIVERSAL

        if math.isfinite(r_ref) and 8.0 < r_ref < 9.0:
            return r_ref

        logger.warning(
            'metadata gas_constant_ref=%r is implausible; falling back to R_UNIVERSAL',
            r_ref,
        )
        return R_UNIVERSAL

    def migrate_phase_schema(self) -> None:
        """Explicitly add empty phase tables. Reimport source data to populate."""
        if self.conn is None:
            raise RuntimeError('Database not connected')
        _migrate_phase_schema(self.conn)

    def _phase_rows(self, species_id: int) -> list[sqlite3.Row]:
        """Fetch source blocks without assuming the extension exists."""
        if self.conn is None:
            raise RuntimeError('Database not connected')
        if not self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='phase_schema'"
        ).fetchone():
            return []
        return self.conn.execute(
            """SELECT r.*,i.ordinal,i.interval_id,i.temp_min,i.temp_max
               FROM phase_records r JOIN phase_intervals i ON i.record_id=r.id
               WHERE r.species_id=? ORDER BY r.dataset,r.source_line,i.ordinal""",
            (species_id,),
        ).fetchall()

    def _phase_boundaries(self, species_id: int) -> list[sqlite3.Row]:
        """Return the specific endpoints, even when a species has repeated fits."""
        if self.conn is None:
            raise RuntimeError('Database not connected')
        return self.conn.execute(
            """SELECT t.*,a.name AS lower_name,b.name AS upper_name,
                      a.dataset,a.composition AS lower_composition,
                      b.composition AS upper_composition,b.dataset AS upper_dataset,
                      l.interval_id AS left_fit,r.interval_id AS right_fit
               FROM phase_transitions t
               JOIN phase_records a ON a.id=t.lower_id
               JOIN phase_records b ON b.id=t.upper_id
               JOIN phase_intervals l ON l.record_id=a.id AND l.temp_max=t.temperature
               JOIN phase_intervals r ON r.record_id=b.id AND r.temp_min=t.temperature
               WHERE a.species_id=? OR b.species_id=?
               ORDER BY t.temperature,t.lower_id,t.upper_id""",
            (species_id, species_id),
        ).fetchall()

    def _phase_fit(self, interval_id: int | None) -> NASACoefficients | None:
        if self.conn is None:
            raise RuntimeError('Database not connected')
        row = self.conn.execute(
            'SELECT * FROM coefficients WHERE interval_id=?', (interval_id,)
        ).fetchone()
        return NASACoefficients.from_mapping(row) if row else None

    def migrate_metadata(self) -> None:
        """Add canonical dataset metadata to a connected legacy database.

        This explicit, idempotent operation changes only the additive
        ``metadata`` table. It never rebuilds or alters thermochemical rows.
        """
        if self.cursor is None or self.conn is None:
            raise RuntimeError('Database not connected')

        self.cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        self.cursor.executemany(
            """
            INSERT INTO metadata (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            [
                (GAS_CONSTANT_REF_KEY, GAS_CONSTANT_REF_VALUE),
                (GAS_CONSTANT_REF_SOURCE_KEY, R_GLENN_SOURCE),
            ],
        )
        self.conn.commit()

    # ------------------------------------------------------------------
    # Legacy comparison statistics
    # ------------------------------------------------------------------
    def _coefficient_model(
        self, species_id: int, number: int
    ) -> CoefficientModel | None:
        if self.conn is None:
            raise RuntimeError('Database not connected')
        if not self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='coefficient_covariances'"
        ).fetchone():
            return None
        rows = self.conn.execute(
            """SELECT c.* FROM coefficient_covariances c
            JOIN phase_intervals i USING(record_id,ordinal)
            JOIN temperature_intervals t ON t.id=i.interval_id
            WHERE t.species_id=? AND t.interval_number=?""",
            (species_id, number),
        ).fetchall()
        if not rows:
            return None
        if len(rows) != 1:
            raise ValueError('Ambiguous source')
        row = rows[0]
        return CoefficientModel(
            json.loads(row['matrix_json']),
            row['source'],
            tuple(json.loads(row['parameter_order'])),
            tuple(json.loads(row['units'])),
        )

    def _shomate(self, species_id: int) -> list[sqlite3.Row]:
        if self.conn is None:
            raise RuntimeError('Database not connected')
        if not self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='shomate_v1'"
        ).fetchone():
            return []
        return self.conn.execute(
            'SELECT * FROM shomate_v1 WHERE species_id=? ORDER BY lo', (species_id,)
        ).fetchall()

    def _uncertainty_table_exists(self) -> bool:
        """Return whether this database has the additive uncertainty table."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            ('species_uncertainty',),
        )
        return self.cursor.fetchone() is not None

    def migrate_uncertainty(self) -> None:
        """Create the additive ``species_uncertainty`` table if absent.

        Idempotent: existing rows are never touched. The table is optional,
        like ``metadata``, so a legacy database without it remains valid.
        """
        if self.cursor is None or self.conn is None:
            raise RuntimeError('Database not connected')

        self.cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS species_uncertainty (
                species_id INTEGER PRIMARY KEY
                    REFERENCES species(id) ON DELETE CASCADE,
                cp_rel_bias REAL,
                cp_rel_2sigma REAL,
                h_rel_bias REAL,
                h_rel_2sigma REAL,
                s_abs_2sigma REAL,
                n_ref_points INTEGER,
                source TEXT CHECK(source IN ('nist-janaf', 'extrapolated')),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.commit()

    def populate_uncertainty(self, rows: Sequence[dict[str, Any]]) -> int:
        """Insert or replace historical per-species comparison statistics.

        Args:
            rows: Mappings keyed by the ``species_uncertainty`` columns;
                ``species_id`` is required and must reference a species.

        Returns:
            Number of rows written.
        """
        if self.cursor is None or self.conn is None:
            raise RuntimeError('Database not connected')
        if not self._uncertainty_table_exists():
            self.migrate_uncertainty()

        columns = (
            'species_id',
            'cp_rel_bias',
            'cp_rel_2sigma',
            'h_rel_bias',
            'h_rel_2sigma',
            's_abs_2sigma',
            'n_ref_points',
            'source',
        )
        self.cursor.executemany(
            f"""
            INSERT INTO species_uncertainty ({', '.join(columns)})
            VALUES ({', '.join('?' for _ in columns)})
            ON CONFLICT(species_id) DO UPDATE SET
                cp_rel_bias = excluded.cp_rel_bias,
                cp_rel_2sigma = excluded.cp_rel_2sigma,
                h_rel_bias = excluded.h_rel_bias,
                h_rel_2sigma = excluded.h_rel_2sigma,
                s_abs_2sigma = excluded.s_abs_2sigma,
                n_ref_points = excluded.n_ref_points,
                source = excluded.source,
                updated_at = CURRENT_TIMESTAMP
            """,
            [tuple(row[c] for c in columns) for row in rows],
        )
        self.conn.commit()
        return len(rows)

    def get_uncertainty(self, species_id: int) -> dict[str, Any] | None:
        """Return the historical comparison summary for a species, if present.

        Args:
            species_id: Database ID of the species.

        Returns:
            Dict of the ``species_uncertainty`` row, or None when the table
            is absent or the species has no entry.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        if not self._uncertainty_table_exists():
            return None
        self.cursor.execute(
            'SELECT * FROM species_uncertainty WHERE species_id = ?', (species_id,)
        )
        row = self.cursor.fetchone()
        return dict(row) if row is not None else None

    # ------------------------------------------------------------------
    # Database validation
    # ------------------------------------------------------------------
    def validate_database(self) -> dict[str, Any]:
        """Run integrity and semantic checks and return a validation report.

        Returns:
            Dict with ``valid`` (bool), ``errors`` (list[str]),
            ``warnings`` (list[str]), and ``counts`` (dict[str, int]).
        """
        if self.cursor is None or self.conn is None:
            raise RuntimeError('Database not connected')

        cur = self.cursor
        errors: list[str] = []
        warnings: list[str] = []
        counts: dict[str, int] = {}

        def _scalar(sql: str, params: tuple = ()) -> int:
            cur.execute(sql, params)
            return int(cur.fetchone()[0])

        missing = []
        for table in ('species', 'temperature_intervals', 'coefficients'):
            cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            )
            if cur.fetchone() is None:
                missing.append(table)

        if missing:
            errors.append('missing required table(s): ' + ', '.join(missing))
            return {
                'valid': False,
                'errors': errors,
                'warnings': warnings,
                'counts': {},
            }

        counts['total_species'] = _scalar('SELECT COUNT(*) FROM species')
        counts['total_intervals'] = _scalar(
            'SELECT COUNT(*) FROM temperature_intervals'
        )
        counts['total_coeff_sets'] = _scalar('SELECT COUNT(*) FROM coefficients')

        orphans = _scalar(
            'SELECT COUNT(*) FROM coefficients c '
            'LEFT JOIN temperature_intervals ti ON c.interval_id = ti.id '
            'WHERE ti.id IS NULL'
        )
        if orphans:
            errors.append(f'{orphans} coefficient row(s) reference a missing interval')

        orphans = _scalar(
            'SELECT COUNT(*) FROM temperature_intervals ti '
            'LEFT JOIN species s ON ti.species_id = s.id '
            'WHERE s.id IS NULL'
        )
        if orphans:
            errors.append(f'{orphans} interval row(s) reference a missing species')

        dup = _scalar(
            'SELECT COUNT(*) FROM (SELECT interval_id, COUNT(*) AS n '
            'FROM coefficients GROUP BY interval_id) WHERE n != 1'
        )
        if dup:
            errors.append(f'{dup} interval(s) do not have exactly one coefficient row')

        mismatch = _scalar(
            'SELECT COUNT(*) FROM species s WHERE s.num_intervals != '
            '(SELECT COUNT(*) FROM temperature_intervals ti '
            'WHERE ti.species_id = s.id)'
        )
        if mismatch:
            errors.append(
                f'{mismatch} species have num_intervals disagreeing '
                'with actual interval rows'
            )

        bad_bounds = _scalar(
            'SELECT COUNT(*) FROM temperature_intervals '
            'WHERE temp_min IS NULL OR temp_max IS NULL OR temp_min >= temp_max'
        )
        if bad_bounds:
            errors.append(
                f'{bad_bounds} interval(s) have non-finite or unordered bounds'
            )

        bad_coeffs = _scalar(
            'SELECT COUNT(*) FROM coefficients WHERE a1 IS NULL OR a2 IS NULL '
            'OR a3 IS NULL OR a4 IS NULL OR a5 IS NULL OR a6 IS NULL '
            'OR a7 IS NULL OR b1 IS NULL OR b2 IS NULL'
        )
        if bad_coeffs:
            errors.append(f'{bad_coeffs} coefficient set(s) contain NULL values')

        bad_names = _scalar(
            "SELECT COUNT(*) FROM species WHERE name LIKE '%.%D%' OR name LIKE '%.%E%'"
        )
        if bad_names:
            errors.append(
                f'{bad_names} species name(s) look like FORTRAN coefficient tokens'
            )

        bad_mw = _scalar(
            'SELECT COUNT(*) FROM species '
            'WHERE molecular_weight IS NULL OR molecular_weight <= 0'
        )
        if bad_mw:
            warnings.append(
                f'{bad_mw} species have NULL or non-positive molecular weight'
            )

        # phase_detail integrity (FI-1).  Only checked when the column exists
        # (databases built before 0.5.0 lack it and must be rebuilt).
        cur.execute('PRAGMA table_info(species)')
        species_cols = {row[1] for row in cur.fetchall()}
        if 'phase_detail' in species_cols:
            null_pd = _scalar('SELECT COUNT(*) FROM species WHERE phase_detail IS NULL')
            if null_pd:
                errors.append(
                    f'{null_pd} species have NULL phase_detail '
                    '(rebuild the database from thermo.inp)'
                )
            bad_pd = _scalar(
                'SELECT COUNT(*) FROM species '
                "WHERE phase_detail NOT IN ('gas', 'liquid', 'solid')"
            )
            if bad_pd:
                errors.append(f'{bad_pd} species have an invalid phase_detail')
            inconsistent = _scalar(
                'SELECT COUNT(*) FROM species WHERE '
                "(phase = 'gas' AND phase_detail != 'gas') OR "
                "(phase = 'condensed' AND phase_detail NOT IN ('liquid', 'solid'))"
            )
            if inconsistent:
                errors.append(
                    f'{inconsistent} species have phase inconsistent with phase_detail'
                )
            counts['phase_detail_gas'] = _scalar(
                "SELECT COUNT(*) FROM species WHERE phase_detail = 'gas'"
            )
            counts['phase_detail_liquid'] = _scalar(
                "SELECT COUNT(*) FROM species WHERE phase_detail = 'liquid'"
            )
            counts['phase_detail_solid'] = _scalar(
                "SELECT COUNT(*) FROM species WHERE phase_detail = 'solid'"
            )

        tables = {
            row[0]
            for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        for table in (
            'phase_records',
            'phase_intervals',
            'phase_transitions',
            'coefficient_covariances',
            'shomate_v1',
        ):
            if table in tables:
                counts[table] = _scalar(f'SELECT COUNT(*) FROM {table}')
        if 'shomate_v1' in tables and _scalar("""
                SELECT COUNT(*) FROM shomate_v1 r
                LEFT JOIN species s ON s.id=r.species_id
                WHERE s.id IS NULL OR trim(r.source)='' OR r.lo<=0 OR r.lo>=r.hi
                OR r.a+r.b+r.c+r.d+r.e+r.f+r.g+r.h IS NULL"""):
            errors.append('Invalid Shomate reference')
        if 'phase_intervals' in tables and _scalar("""
            SELECT COUNT(*) FROM phase_intervals i
            LEFT JOIN temperature_intervals t ON t.id=i.interval_id
            WHERE i.interval_id IS NOT NULL AND
            (t.id IS NULL OR i.temp_min!=t.temp_min OR i.temp_max!=t.temp_max)"""):
            errors.append('Inconsistent phase interval')
        if self._uncertainty_table_exists():
            counts['uncertainty_rows'] = _scalar(
                'SELECT COUNT(*) FROM species_uncertainty'
            )
            orphans = _scalar(
                'SELECT COUNT(*) FROM species_uncertainty su '
                'LEFT JOIN species s ON su.species_id = s.id '
                'WHERE s.id IS NULL'
            )
            if orphans:
                errors.append(
                    f'{orphans} uncertainty row(s) reference a missing species'
                )
            bad_source = _scalar(
                'SELECT COUNT(*) FROM species_uncertainty '
                "WHERE source NOT IN ('nist-janaf', 'extrapolated')"
            )
            if bad_source:
                errors.append(f'{bad_source} uncertainty row(s) have an invalid source')

        return {
            'valid': not errors,
            'errors': errors,
            'warnings': warnings,
            'counts': counts,
        }

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def get_statistics(self) -> DatabaseStats:
        """Get database statistics.

        Returns:
            DatabaseStats with totals, phase counts, and average
            molecular weight.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')

        self.cursor.execute('SELECT COUNT(*) FROM species')
        total_species = int(self.cursor.fetchone()[0])

        self.cursor.execute('SELECT COUNT(*) FROM temperature_intervals')
        total_intervals = int(self.cursor.fetchone()[0])

        self.cursor.execute('SELECT COUNT(*) FROM coefficients')
        total_coeff_sets = int(self.cursor.fetchone()[0])

        self.cursor.execute('SELECT phase, COUNT(*) FROM species GROUP BY phase')
        species_by_phase = dict(self.cursor.fetchall())

        self.cursor.execute(
            'SELECT AVG(molecular_weight) FROM species '
            'WHERE molecular_weight IS NOT NULL'
        )
        avg_molecular_weight = self.cursor.fetchone()[0]

        return DatabaseStats(
            total_species=total_species,
            total_intervals=total_intervals,
            total_coeff_sets=total_coeff_sets,
            species_by_phase=species_by_phase,
            avg_molecular_weight=avg_molecular_weight,
        )

    # ------------------------------------------------------------------
    # Species lookup
    # ------------------------------------------------------------------
    def find_species(
        self,
        name: str,
        exact_match: bool = False,
        phase_detail: str | None = None,
        case_sensitive: bool = False,
    ) -> list[SpeciesInfo]:
        """Find species by name, optionally filtered by phase_detail.

        Args:
            name: Search pattern.
            exact_match: Match the full species name instead of searching
                for a substring in the name or formula.
            phase_detail: Optional 'gas'|'liquid'|'solid' filter.
            case_sensitive: Respect capitalization (e.g. CO and Co). Defaults
                to False. Case-sensitive substring searches treat the
                search text literally.

        Returns:
            List of matching SpeciesInfo (max 20).
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')

        detail_clause = ' AND phase_detail = ?' if phase_detail is not None else ''

        exact = (
            'name COLLATE BINARY = ?' if case_sensitive else 'UPPER(name) = UPPER(?)'
        )
        params: list[str] = []
        if exact_match:
            condition = exact
            params.append(name)
        elif case_sensitive:
            condition = '(instr(name, ?) > 0 OR instr(formula, ?) > 0)'
            params.extend([name, name])
        else:
            condition = '(name LIKE ? OR formula LIKE ?)'
            params.extend([f'%{name}%', f'%{name}%'])

        if phase_detail is not None:
            params.append(phase_detail)
        order = 'name'
        if not exact_match:
            order = f'CASE WHEN {exact} THEN 0 ELSE 1 END, name'
            params.append(name)

        self.cursor.execute(
            f"""
            SELECT id, name, formula, phase, phase_detail, molecular_weight,
                   heat_of_formation_298K, num_intervals, comments
            FROM species
            WHERE {condition}{detail_clause}
            ORDER BY {order}
            LIMIT 20
            """,
            params,
        )

        return [SpeciesInfo.from_mapping(row) for row in self.cursor.fetchall()]

    def get_species_data(self, species_id: int) -> SpeciesData | None:
        """Get complete data for a species with all its intervals.

        Args:
            species_id: Database ID of the species.

        Returns:
            SpeciesData with its ``intervals`` tuple, or None if not found.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute('SELECT * FROM species WHERE id = ?', (species_id,))
        row = self.cursor.fetchone()
        if not row:
            return None

        species_info = SpeciesInfo.from_mapping(row)

        self.cursor.execute(
            """
            SELECT ti.interval_number, ti.temp_min, ti.temp_max,
                   ti.h_298_to_0,
                   c.a1, c.a2, c.a3, c.a4, c.a5, c.a6, c.a7, c.b1, c.b2
            FROM temperature_intervals ti
            LEFT JOIN coefficients c ON ti.id = c.interval_id
            WHERE ti.species_id = ?
            ORDER BY ti.interval_number
            """,
            (species_id,),
        )

        intervals = []
        for row in self.cursor.fetchall():
            intervals.append(
                IntervalData(
                    interval_number=row['interval_number'],
                    temp_min=row['temp_min'],
                    temp_max=row['temp_max'],
                    h_298_to_0=row['h_298_to_0'],
                    coefficients=NASACoefficients(
                        a1=row['a1'],
                        a2=row['a2'],
                        a3=row['a3'],
                        a4=row['a4'],
                        a5=row['a5'],
                        a6=row['a6'],
                        a7=row['a7'],
                        b1=row['b1'],
                        b2=row['b2'],
                    ),
                )
            )

        return SpeciesData(
            id=species_info.id,
            name=species_info.name,
            formula=species_info.formula,
            phase=species_info.phase,
            phase_detail=species_info.phase_detail,
            molecular_weight=species_info.molecular_weight,
            heat_of_formation_298K=species_info.heat_of_formation_298K,
            num_intervals=species_info.num_intervals,
            comments=species_info.comments,
            reference_code=species_info.reference_code,
            intervals=tuple(intervals),
        )

    def get_species_info(self, species_id: int) -> SpeciesInfo | None:
        """Get lightweight species metadata without loading intervals.

        Args:
            species_id: Database ID of the species.

        Returns:
            SpeciesInfo, or None if the species is not found.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            """
            SELECT id, name, formula, phase, phase_detail, molecular_weight,
                   heat_of_formation_298K, num_intervals, comments,
                   reference_code
            FROM species
            WHERE id = ?
            """,
            (species_id,),
        )
        row = self.cursor.fetchone()
        if not row:
            return None
        return SpeciesInfo.from_mapping(row)

    def get_temperature_bounds(self, species_id: int) -> tuple[float, float] | None:
        """Return the overall [temp_min, temp_max] covered by a species.

        Args:
            species_id: Database ID of the species.

        Returns:
            Tuple of (min_temp, max_temp), or None if the species has no
            intervals.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            'SELECT MIN(temp_min), MAX(temp_max) FROM temperature_intervals '
            'WHERE species_id = ?',
            (species_id,),
        )
        row = self.cursor.fetchone()
        if row is None or row[0] is None or row[1] is None:
            return None
        return (row[0], row[1])

    def get_species_for_temperature(
        self, species_id: int, temperature: float
    ) -> IntervalData | None:
        """Get the interval and coefficients valid at a specific temperature.

        Args:
            species_id: Database ID of the species.
            temperature: Temperature in Kelvin.

        Returns:
            IntervalData, or None if the temperature is out of range.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        # A small tolerance (1e-9 K) is added to temp_max so that
        # temperatures exactly on an interval boundary are accepted
        # in either adjacent interval.  ORDER BY interval_number
        # guarantees deterministic selection when both intervals
        # cover the same temperature (prefers the lower interval).
        self.cursor.execute(
            """
            SELECT ti.interval_number, ti.temp_min, ti.temp_max,
                   ti.h_298_to_0,
                   c.a1, c.a2, c.a3, c.a4, c.a5, c.a6, c.a7, c.b1, c.b2
            FROM temperature_intervals ti
            LEFT JOIN coefficients c ON ti.id = c.interval_id
            WHERE ti.species_id = ?
              AND ti.temp_min <= ?
              AND ti.temp_max + 1e-9 >= ?
            ORDER BY ti.interval_number
            LIMIT 1
            """,
            (species_id, temperature, temperature),
        )

        row = self.cursor.fetchone()
        if not row:
            return None

        return IntervalData(
            interval_number=row['interval_number'],
            temp_min=row['temp_min'],
            temp_max=row['temp_max'],
            h_298_to_0=row['h_298_to_0'],
            coefficients=NASACoefficients(
                a1=row['a1'],
                a2=row['a2'],
                a3=row['a3'],
                a4=row['a4'],
                a5=row['a5'],
                a6=row['a6'],
                a7=row['a7'],
                b1=row['b1'],
                b2=row['b2'],
            ),
        )

    def list_species_page(
        self, page: int = 1, page_size: int = 20
    ) -> tuple[list[SpeciesInfo], int]:
        """List species with pagination.

        Args:
            page: Page number (1-based).
            page_size: Number of species per page.

        Returns:
            Tuple of (species_list, total_pages).
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute('SELECT COUNT(*) FROM species')
        total = self.cursor.fetchone()[0]

        offset = (page - 1) * page_size
        self.cursor.execute(
            """
            SELECT id, name, phase, phase_detail, molecular_weight,
                   heat_of_formation_298K, num_intervals
            FROM species
            ORDER BY name
            LIMIT ? OFFSET ?
            """,
            (page_size, offset),
        )

        species = [SpeciesInfo.from_mapping(row) for row in self.cursor.fetchall()]

        total_pages = (total + page_size - 1) // page_size
        return species, total_pages

    def list_all_species(self, phase_detail: str | None = None) -> list[SpeciesInfo]:
        """List every species in a single ordered query.

        Args:
            phase_detail: Optional 'gas'|'liquid'|'solid' filter.

        Returns:
            List of all SpeciesInfo ordered by name.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        detail_clause = 'WHERE phase_detail = ?' if phase_detail is not None else ''
        self.cursor.execute(
            f"""
            SELECT id, name, formula, phase, phase_detail, molecular_weight,
                   heat_of_formation_298K, num_intervals, comments
            FROM species
            {detail_clause}
            ORDER BY name
            """,
            () if phase_detail is None else (phase_detail,),
        )
        return [SpeciesInfo.from_mapping(row) for row in self.cursor.fetchall()]

    # ------------------------------------------------------------------
    # NASA polynomial calculations (Cp/R, H/RT, S/R)
    # ------------------------------------------------------------------
    @staticmethod
    def _coeff_dict(
        coeffs: NASACoefficients | dict[str, float],
    ) -> dict[str, float]:
        """Normalise coefficients to a plain dict (accepts NASACoefficients)."""
        if isinstance(coeffs, NASACoefficients):
            return asdict(coeffs)
        return coeffs

    @staticmethod
    def calculate_cp(
        coeffs: NASACoefficients | dict[str, float], temperature: float
    ) -> float:
        """Calculate Cp(T)/R using NASA-9 polynomial coefficients.

        Args:
            coeffs: Dict with keys a1-a7.
            temperature: Temperature in Kelvin.

        Returns:
            Dimensionless Cp/R.
        """
        T = temperature
        a = ThermoDBQuery._coeff_dict(coeffs)
        return (
            a['a1'] / T**2
            + a['a2'] / T
            + a['a3']
            + a['a4'] * T
            + a['a5'] * T**2
            + a['a6'] * T**3
            + a['a7'] * T**4
        )

    @staticmethod
    def calculate_h(
        coeffs: NASACoefficients | dict[str, float], temperature: float
    ) -> float:
        """Calculate H°(T)/RT using NASA-9 polynomial coefficients.

        Args:
            coeffs: Dict with keys a1-a7, b1.
            temperature: Temperature in Kelvin.

        Returns:
            Dimensionless H/(RT).
        """
        T = temperature
        a = ThermoDBQuery._coeff_dict(coeffs)
        return (
            -a['a1'] / T**2
            + a['a2'] * math.log(T) / T
            + a['a3']
            + a['a4'] * T / 2
            + a['a5'] * T**2 / 3
            + a['a6'] * T**3 / 4
            + a['a7'] * T**4 / 5
            + a['b1'] / T
        )

    @staticmethod
    def calculate_s(
        coeffs: NASACoefficients | dict[str, float], temperature: float
    ) -> float:
        """Calculate S°(T)/R using NASA-9 polynomial coefficients.

        Args:
            coeffs: Dict with keys a1-a7, b2.
            temperature: Temperature in Kelvin.

        Returns:
            Dimensionless S/R.
        """
        T = temperature
        a = ThermoDBQuery._coeff_dict(coeffs)
        return (
            -a['a1'] / (2 * T**2)
            - a['a2'] / T
            + a['a3'] * math.log(T)
            + a['a4'] * T
            + a['a5'] * T**2 / 2
            + a['a6'] * T**3 / 3
            + a['a7'] * T**4 / 4
            + a['b2']
        )
