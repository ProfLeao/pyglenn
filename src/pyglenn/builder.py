#!/usr/bin/env python3
"""
Database builder: converts thermo.inp (NASA FORTRAN format) → SQLite3.

FORTRAN Record Structure (Appendix C):
  RECORD 1 – Species identification
  RECORD 2 – General information
  RECORD 3 – Temperature interval definition
  RECORD 4 – First 5 polynomial coefficients
  RECORD 5 – Last 2 coefficients + integration constants

Records 3–5 repeat for each temperature interval.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import sqlite3
from itertools import pairwise
from pathlib import Path
from typing import Any

from .database import (
    GAS_CONSTANT_REF_KEY,
    GAS_CONSTANT_REF_SOURCE_KEY,
    GAS_CONSTANT_REF_VALUE,
    R_GLENN_SOURCE,
    _migrate_phase_schema,
)

logger = logging.getLogger(__name__)

# Regex: match FORTRAN double-precision scientific notation (e.g. 1.234567890D+05)
_FORTRAN_D_RE = re.compile(r'\d\.\d{0,9}D[+\-]\d{1,2}', re.IGNORECASE)


# Evidence applies only to this LF-normalized release of thermo.inp.
# JANAF identifies the transition and temperature, not the NASA coefficients
# or pressure. NASA/TP-2002-211556 gives 1 atm for both condensed phases.
_GLENN_DATASET = 'dd6aaac2a87b57f7b70f2efe907cb33aedc351dae622cf807a96db8b0b0faa5f'
# (lower record, upper record, T in K, independent transition identification)
_TRANSITIONS = (
    ('Cr(cr)', 'Cr(L)', 2130, 'Cr-001'),
    ('Ni(cr)', 'Ni(L)', 1728, 'Ni-001'),
    ('Co(a)', 'Co(b)', 700.1, 'Co-001'),
    ('Co(b)', 'Co(L)', 1768, 'Co-001'),
    ('W(cr)', 'W(L)', 3680, 'W-001'),
    ('V(cr)', 'V(L)', 2190, 'V-001'),
    ('Mo(cr)', 'Mo(L)', 2896, 'Mo-001'),
    ('Zn(cr)', 'Zn(L)', 692.73, 'Zn-001'),
    ('Zr(a)', 'Zr(b)', 1135, 'Zr-001'),
    ('Zr(b)', 'Zr(L)', 2125, 'Zr-001'),
    ('Fe(a)', 'Fe(c)', 1184, 'Fe-003'),
    ('Fe(c)', 'Fe(d)', 1665, 'Fe-003'),
    ('Fe(d)', 'Fe(L)', 1809, 'Fe-003'),
    ('Mn(a)', 'Mn(b)', 980, 'Mn-001'),
    ('Mn(b)', 'Mn(c)', 1361, 'Mn-001'),
    ('Mn(c)', 'Mn(d)', 1412, 'Mn-001'),
    ('Mn(d)', 'Mn(L)', 1519, 'Mn-001'),
    ('Ta(cr)', 'Ta(L)', 3258, 'Ta-001'),
    ('Nb(cr)', 'Nb(L)', 2750, 'Nb-001'),
    ('Mg(cr)', 'Mg(L)', 923, 'Mg-001'),
    ('Ca(a)', 'Ca(b)', 716, 'Ca-001'),
    ('Ca(b)', 'Ca(L)', 1115, 'Ca-001'),
    ('Sr(a)', 'Sr(b)', 820, 'Sr-001'),
    ('TiN(cr)', 'TiN(L)', 3220, 'NASA/TP-2002-211556 Appendix C'),
)


class ThermoDBBuilder:
    """Build a SQLite database from a thermo.inp file."""

    def __init__(self, inp_file: str, db_file: str) -> None:
        self.inp_file: Path = Path(inp_file)
        self.db_file: Path = Path(db_file)
        self.conn: sqlite3.Connection | None = None
        self.cursor: sqlite3.Cursor | None = None

    # ------------------------------------------------------------------
    # Database lifecycle
    # ------------------------------------------------------------------
    def connect(self) -> None:
        """Connect to (or create) the SQLite database."""
        self.conn = sqlite3.connect(str(self.db_file))
        self.cursor = self.conn.cursor()
        self.cursor.execute('PRAGMA foreign_keys = ON')
        self.cursor.execute('PRAGMA journal_mode = WAL').fetchone()

    def close(self) -> None:
        """Close the database connection."""
        if self.conn:
            self.conn.commit()
            self.conn.close()
            self.conn = None
            self.cursor = None

    # ------------------------------------------------------------------
    # Schema
    # ------------------------------------------------------------------
    def create_tables(self) -> None:
        """Create the normalised table structure."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS species (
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
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS temperature_intervals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                species_id INTEGER NOT NULL,
                interval_number INTEGER NOT NULL,
                temp_min REAL NOT NULL,
                temp_max REAL NOT NULL,
                h_298_to_0 REAL,
                FOREIGN KEY (species_id)
                    REFERENCES species(id) ON DELETE CASCADE,
                UNIQUE(species_id, interval_number)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS coefficients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                interval_id INTEGER NOT NULL UNIQUE,
                a1 REAL, a2 REAL, a3 REAL, a4 REAL, a5 REAL,
                a6 REAL, a7 REAL,
                b1 REAL, b2 REAL,
                FOREIGN KEY (interval_id)
                    REFERENCES temperature_intervals(id) ON DELETE CASCADE
            )
        """)

        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS file_metadata (
                id INTEGER PRIMARY KEY,
                temp_min_global REAL,
                temp_500_K REAL,
                temp_1500_K REAL,
                temp_max_global REAL,
                reference_date TEXT,
                total_species INTEGER
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        assert self.conn is not None
        self.conn.commit()

    def write_metadata(self) -> None:
        """Write canonical dataset metadata using idempotent upserts.

        The method intentionally does not commit; callers can include metadata
        writes in the same transaction as a database build.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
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

    # ------------------------------------------------------------------
    # Low-level parsers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_float(value: str) -> float | None:
        """Parse a FORTRAN-style float ('D' → 'E').

        Args:
            value: String possibly in FORTRAN D notation.

        Returns:
            Float value or None if parsing fails.
        """
        if not value or not value.strip():
            return None
        try:
            return float(value.strip().replace('D', 'E').replace('d', 'e'))
        except ValueError:
            return None

    @staticmethod
    def parse_species_record(line: str) -> tuple[str, str]:
        """Extract species name (cols 1-16) and comments (cols 19-80).

        Args:
            line: RECORD 1 line from thermo.inp.

        Returns:
            Tuple of (species_name, comments).
        """
        name = line[0:16].strip() if len(line) > 16 else line.strip()
        comments = line[18:80].strip() if len(line) > 18 else ''
        return name, comments

    @staticmethod
    def classify_phase_detail(name: str, phase_code: str) -> str:
        """Derive ``phase_detail`` (gas/liquid/solid) from code + name.

        The NASA CEA phase indicator (cols 51-52) only distinguishes gas
        (``0``) from condensed (``1``-``5``); see ``docs/logicofthermo.md``.
        Solid vs liquid is carried by the species name: ``(L)`` marks a
        liquid. Condensed species without a phase suffix (e.g. the liquid
        fuels ``IRFNA``/``JP-4``/``RP-1``) have zero temperature intervals
        and are not loaded into the database.
        """
        if phase_code == '0':
            return 'gas'
        if '(L)' in name:
            return 'liquid'
        return 'solid'

    def parse_general_info_record(self, line: str) -> dict[str, Any]:
        """Parse RECORD 2 – general information.

        Args:
            line: RECORD 2 line from thermo.inp.

        Returns:
            Dict with num_intervals, ref_code, phase_code, phase,
            molecular_weight, heat_of_formation.
        """
        data: dict[str, Any] = {}

        try:
            num_int_str = line[0:2].strip()
            data['num_intervals'] = int(num_int_str) if num_int_str.isdigit() else 0

            data['ref_code'] = line[3:9].strip()

            phase_code = line[50:52].strip()
            data['phase_code'] = phase_code
            data['phase'] = 'condensed' if phase_code and phase_code != '0' else 'gas'

            data['molecular_weight'] = self.parse_float(line[52:65])
            data['heat_of_formation'] = self.parse_float(line[65:80])
        except Exception as e:
            logger.warning('Error parsing RECORD 2: %s', e)

        return data

    @staticmethod
    def parse_temp_interval_record(line: str) -> dict[str, Any]:
        """Parse RECORD 3 – temperature interval.

        Args:
            line: RECORD 3 line from thermo.inp.

        Returns:
            Dict with temp_min, temp_max, h_298_to_0.
        """
        data: dict[str, Any] = {}

        temp_min_str = line[0:11].strip() if len(line) > 11 else ''
        temp_max_str = line[11:22].strip() if len(line) > 22 else ''
        h298_str = line[65:80].strip()

        data['temp_min'] = ThermoDBBuilder.parse_float(temp_min_str)
        data['temp_max'] = ThermoDBBuilder.parse_float(temp_max_str)
        data['h_298_to_0'] = ThermoDBBuilder.parse_float(h298_str)

        return data

    @staticmethod
    def parse_coefficients_record(lines: list[str]) -> dict[str, Any]:
        """Parse RECORDS 4-5 – polynomial coefficients.

        Args:
            lines: Two lines containing a1-a7 and b1-b2.

        Returns:
            Dict with keys a1-a7, b1, b2.
        """
        coeffs: dict[str, Any] = {}

        line4 = lines[0] if len(lines) > 0 else ''
        coeffs['a1'] = ThermoDBBuilder.parse_float(line4[0:16])
        coeffs['a2'] = ThermoDBBuilder.parse_float(line4[16:32])
        coeffs['a3'] = ThermoDBBuilder.parse_float(line4[32:48])
        coeffs['a4'] = ThermoDBBuilder.parse_float(line4[48:64])
        coeffs['a5'] = ThermoDBBuilder.parse_float(line4[64:80])

        line5 = lines[1] if len(lines) > 1 else ''
        coeffs['a6'] = ThermoDBBuilder.parse_float(line5[0:16])
        coeffs['a7'] = ThermoDBBuilder.parse_float(line5[16:32])
        coeffs['b1'] = ThermoDBBuilder.parse_float(line5[48:64])
        coeffs['b2'] = ThermoDBBuilder.parse_float(line5[64:80])

        return coeffs

    # ------------------------------------------------------------------
    # File reading & line-type detection
    # ------------------------------------------------------------------
    @staticmethod
    def _read_records(data: bytes) -> list[tuple[int, str]]:
        """Retain physical line numbers even when filtering comments."""
        return [
            (number, line)
            for number, line in enumerate(data.decode('utf-8-sig').splitlines(), 1)
            if line.strip() and not line.lstrip().startswith('!')
        ]

    def read_thermo_file(self) -> list[str]:
        """Read thermo.inp, stripping comments and blank lines."""
        return [line for _, line in self._read_records(self.inp_file.read_bytes())]

    @staticmethod
    def is_temperature_line(line: str) -> bool:
        """Detect RECORD 3 (temperature interval).

        A temperature line has two valid floats in cols 0-11 and 11-22
        where the first is strictly less than the second.

        Args:
            line: A line from thermo.inp.

        Returns:
            True if the line appears to be a temperature interval record.
        """
        if len(line) < 22:
            return False
        try:
            t1 = ThermoDBBuilder.parse_float(line[0:11])
            t2 = ThermoDBBuilder.parse_float(line[11:22])
            return t1 is not None and t2 is not None and t1 < t2
        except Exception:
            return False

    @staticmethod
    def is_coefficient_line(line: str) -> bool:
        """Detect coefficient lines containing FORTRAN D notation.

        Uses regex to match the standard FORTRAN double-precision format
        (e.g. ``1.23456789D+01``), which is more robust than substring
        matching.

        Args:
            line: A line from thermo.inp.

        Returns:
            True if the line contains at least one FORTRAN D-format number.
        """
        return bool(_FORTRAN_D_RE.search(line))

    @staticmethod
    def is_species_header(line: str) -> bool:
        """Return whether a line can be a species-identification record.

        A coefficient line can fit entirely inside the fixed-width species-name
        field.  It must therefore be rejected explicitly, rather than relying
        on whitespace in the apparent name.
        """
        name, _ = ThermoDBBuilder.parse_species_record(line)
        return (
            bool(name)
            and len(name.split()) == 1
            and not ThermoDBBuilder.is_temperature_line(line)
            and not ThermoDBBuilder.is_coefficient_line(line)
        )

    @staticmethod
    def _record(records: list[tuple[int, str]], index: int) -> tuple[int, str]:
        if index >= len(records):
            last = records[-1][0] if records else 0
            raise ValueError(f'Unexpected end of input at line {last + 1}')
        return records[index]

    def _parse_intervals(
        self, records: list[tuple[int, str]], start: int, count: int
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Read complete intervals or abort at the offending source line."""
        intervals = []
        for index in range(start, start + 3 * count, 3):
            number, line = self._record(records, index)
            interval = self.parse_temp_interval_record(line)
            low, high = interval['temp_min'], interval['temp_max']
            if (
                low is None
                or high is None
                or not math.isfinite(high)
                or not 0 < low < high
                or line[22:23] != '7'
            ):
                raise ValueError(f'Invalid temperature interval at line {number}')
            # The evaluator assumes the NASA-9 powers. An explicit alternative
            # basis cannot be interpreted as the same nine coefficients.
            if line[23:63].strip():
                powers = [self.parse_float(line[i : i + 5]) for i in range(23, 63, 5)]
                if powers[:7] != [-2, -1, 0, 1, 2, 3, 4] or (
                    line[58:63].strip() and powers[7] != 0
                ):
                    raise ValueError(f'Invalid temperature powers at line {number}')
            heat = interval['h_298_to_0']
            if line[65:80].strip() and (heat is None or not math.isfinite(heat)):
                raise ValueError(f'Invalid enthalpy increment at line {number}')
            first, row4 = self._record(records, index + 1)
            second, row5 = self._record(records, index + 2)
            for row_number, row in ((first, row4), (second, row5)):
                if row[80:].strip():
                    raise ValueError(f'Misaligned coefficients at line {row_number}')
            # The unused eighth polynomial field must be blank or zero.
            if row5[32:48].strip() and self.parse_float(row5[32:48]) != 0:
                raise ValueError(f'Unexpected extra coefficient at line {second}')
            coefficients = self.parse_coefficients_record([row4, row5])
            for key, value in coefficients.items():
                if value is None or not math.isfinite(value):
                    number = first if key in ('a1', 'a2', 'a3', 'a4', 'a5') else second
                    raise ValueError(f'Invalid coefficient {key} at line {number}')
            intervals.append((interval, coefficients))
        return intervals

    # ------------------------------------------------------------------
    # Species/interval insertion helpers
    # ------------------------------------------------------------------
    def _store_record(
        self,
        dataset: str,
        block: list[tuple[int, str]],
        species_id: int | None,
        intervals: list[tuple[dict[str, Any], dict[str, Any]]],
    ) -> int:
        """Preserve each occurrence, even when the legacy view omits a fit."""
        assert self.conn is not None
        number, header = block[0]
        name, comments = self.parse_species_record(header)
        info = block[1][1]
        code = info[50:52].strip()
        detail = self.classify_phase_detail(name, code) if intervals else None
        self.conn.execute(
            """INSERT INTO phase_records
               (species_id,dataset,source_line,name,phase_code,phase_detail,
                composition,reference_code,comments,raw_record)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(dataset,source_line) DO NOTHING""",
            (
                species_id,
                dataset,
                number,
                name,
                int(code),
                detail,
                info[10:50].strip(),
                info[3:9].strip(),
                comments,
                '\n'.join(line for _, line in block),
            ),
        )
        record_id = int(
            self.conn.execute(
                'SELECT id FROM phase_records WHERE dataset=? AND source_line=?',
                (dataset, number),
            ).fetchone()[0]
        )
        for ordinal, (bounds, coeffs) in enumerate(intervals, 1):
            low, high = bounds['temp_min'], bounds['temp_max']
            # A matching range alone does not prove coefficient identity.
            match = self.conn.execute(
                """SELECT t.id FROM temperature_intervals t
                   JOIN coefficients c ON c.interval_id=t.id
                   WHERE t.species_id=? AND t.temp_min=? AND t.temp_max=?
                   AND (a1,a2,a3,a4,a5,a6,a7,b1,b2)=(?,?,?,?,?,?,?,?,?)""",
                (species_id, low, high, *coeffs.values()),
            ).fetchone()
            self.conn.execute(
                """INSERT INTO phase_intervals VALUES (?,?,?,?,?)
                   ON CONFLICT(record_id,ordinal)
                   DO UPDATE SET interval_id=excluded.interval_id""",
                (record_id, ordinal, match[0] if match else None, low, high),
            )
        return record_id

    def _find_species_id(self, name: str) -> int | None:
        """Return the database id of an existing species, or None."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute('SELECT id FROM species WHERE name = ?', (name,))
        row = self.cursor.fetchone()
        return int(row[0]) if row is not None else None

    def _insert_interval(
        self,
        species_id: int,
        interval_number: int,
        interval: dict[str, Any],
        coefficients: dict[str, Any],
    ) -> None:
        """Insert one temperature interval and its coefficient set."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            """
            INSERT INTO temperature_intervals
                (species_id, interval_number, temp_min, temp_max, h_298_to_0)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                species_id,
                interval_number,
                interval['temp_min'],
                interval['temp_max'],
                interval['h_298_to_0'],
            ),
        )
        interval_id = self.cursor.lastrowid
        self.cursor.execute(
            """
            INSERT INTO coefficients
                (interval_id, a1, a2, a3, a4, a5, a6, a7, b1, b2)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (interval_id, *coefficients.values()),
        )

    def _merge_intervals(
        self,
        species_id: int,
        intervals: list[tuple[dict[str, Any], dict[str, Any]]],
    ) -> int:
        """Append intervals that neither duplicate nor overlap existing ranges.

        Returns the number of newly inserted intervals.  Touching endpoints
        are allowed (phase transitions are contiguous by construction).
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            'SELECT interval_number, temp_min, temp_max '
            'FROM temperature_intervals WHERE species_id = ?',
            (species_id,),
        )
        existing: list[tuple[int, float, float]] = self.cursor.fetchall()

        next_number = max((row[0] for row in existing), default=0) + 1
        added = 0

        for interval, coefficients in intervals:
            t_min = float(interval['temp_min'])
            t_max = float(interval['temp_max'])

            duplicate = any(
                math.isclose(t_min, row[1], rel_tol=0.0, abs_tol=1e-9)
                and math.isclose(t_max, row[2], rel_tol=0.0, abs_tol=1e-9)
                for row in existing
            )
            if duplicate:
                logger.debug('Skipping duplicate interval %.1f-%.1f K', t_min, t_max)
                continue

            overlapping = any(t_min < row[2] and t_max > row[1] for row in existing)
            if overlapping:
                logger.warning(
                    'Skipping overlapping interval %.1f-%.1f K', t_min, t_max
                )
                continue

            self._insert_interval(species_id, next_number, interval, coefficients)
            existing.append((next_number, t_min, t_max))
            next_number += 1
            added += 1

        return added

    def _update_num_intervals(self, species_id: int) -> None:
        """Sync ``species.num_intervals`` with the actual interval count."""
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        self.cursor.execute(
            """
            UPDATE species
               SET num_intervals = (
                   SELECT COUNT(*) FROM temperature_intervals
                    WHERE species_id = ?
               )
             WHERE id = ?
            """,
            (species_id, species_id),
        )

    # ------------------------------------------------------------------
    # Main parse & load
    # ------------------------------------------------------------------
    def parse_and_load(self, *, merge_duplicates: bool = False) -> None:
        """Parse the thermo.inp file and populate the database atomically.

        A species is inserted only after every declared interval and its two
        coefficient records have been parsed and validated.  Malformed blocks
        raise ValueError and roll back the entire import.

        Args:
            merge_duplicates: If False (default), a species whose name already
                exists is skipped.  The bundled ``thermo.inp`` repeats names for
                phase transitions, so this drops the higher-temperature
                records.  If True, the new intervals are merged into the
                existing species, skipping exact duplicates and overlapping
                ranges (touching endpoints are allowed), and ``num_intervals``
                is updated to the total row count.
        """
        if self.cursor is None:
            raise RuntimeError('Database not connected')
        if self.conn is None:
            raise RuntimeError('Database not connected')
        source = self.inp_file.read_bytes().replace(b'\r\n', b'\n')
        records = self._read_records(source)
        dataset = hashlib.sha256(source).hexdigest()
        number, header = self._record(records, 0)
        if header.strip().upper() != 'THERMO':
            raise ValueError(f'Expected THERMO at line {number}')
        number, metadata = self._record(records, 1)
        metadata_parts = metadata.split()
        bounds = [self.parse_float(v) or 0.0 for v in metadata_parts[:4]]
        if (
            len(bounds) != 4
            or any(not math.isfinite(v) or v <= 0 for v in bounds)
            or any(x >= y for x, y in pairwise(bounds))
        ):
            raise ValueError(f'Invalid temperature metadata at line {number}')
        species_count = 0
        existing_count = 0
        reference_only = 0

        self.conn.execute('BEGIN')
        try:
            _migrate_phase_schema(self.conn)
            self.write_metadata()
            self.cursor.execute(
                """
                INSERT INTO file_metadata
                    (id, temp_min_global, temp_500_K, temp_1500_K,
                     temp_max_global, reference_date)
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    temp_min_global = excluded.temp_min_global,
                    temp_500_K = excluded.temp_500_K,
                    temp_1500_K = excluded.temp_1500_K,
                    temp_max_global = excluded.temp_max_global,
                    reference_date = excluded.reference_date
                """,
                (*bounds, metadata_parts[4] if len(metadata_parts) > 4 else None),
            )

            index = 2
            while index < len(records):
                number, header = records[index]
                if header.strip().upper() in ('END PRODUCTS', 'END REACTANTS', 'END'):
                    index += 1
                    continue
                if not self.is_species_header(header):
                    raise ValueError(f'Invalid species header at line {number}')
                start = index
                species_name, comments = self.parse_species_record(header)
                number, line = self._record(records, index + 1)
                general_info = self.parse_general_info_record(line)
                mass = general_info['molecular_weight']
                heat = general_info['heat_of_formation']
                if (
                    not line[:2].strip().isdigit()
                    or not general_info['phase_code'].isdigit()
                    or mass is None
                    or not math.isfinite(mass)
                    or mass <= 0
                    or heat is None
                    or not math.isfinite(heat)
                ):
                    raise ValueError(
                        f'Invalid species data for {species_name} at line {number}'
                    )
                num_intervals = general_info['num_intervals']
                index += 2
                if num_intervals == 0:
                    # CEA reactants with a single reference point have no fit.
                    number, line = self._record(records, index)
                    ref = self.parse_float(line[:11])
                    if (
                        ref is None
                        or not math.isfinite(ref)
                        or ref <= 0
                        or self.parse_float(line[11:22]) != 0
                        or line[22:23] != '0'
                    ):
                        raise ValueError(f'Invalid reference record at line {number}')
                    self._store_record(dataset, records[start : index + 1], None, [])
                    reference_only += 1
                    index += 1
                    continue

                intervals = self._parse_intervals(records, index, num_intervals)
                index += 3 * num_intervals

                existing_id = self._find_species_id(species_name)
                if existing_id is None:
                    phase_detail = ThermoDBBuilder.classify_phase_detail(
                        species_name, general_info.get('phase_code', '')
                    )
                    self.cursor.execute(
                        """
                        INSERT INTO species
                            (name, comments, reference_code, phase, phase_detail,
                             molecular_weight, heat_of_formation_298K,
                             num_intervals)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            species_name,
                            comments,
                            general_info.get('ref_code'),
                            general_info.get('phase'),
                            phase_detail,
                            general_info.get('molecular_weight'),
                            general_info.get('heat_of_formation'),
                            num_intervals,
                        ),
                    )
                    species_id = self.cursor.lastrowid
                    if species_id is None:
                        raise RuntimeError('failed to read species id after insert')
                    for interval_number, (interval, coefficients) in enumerate(
                        intervals, 1
                    ):
                        self._insert_interval(
                            species_id, interval_number, interval, coefficients
                        )
                    logger.info('Loaded species: %s', species_name)
                    species_count += 1
                else:
                    existing_count += 1
                    if not merge_duplicates:
                        logger.info(
                            'Species already exists, skipping: %s', species_name
                        )
                    else:
                        added = self._merge_intervals(existing_id, intervals)
                        if added:
                            logger.info(
                                'Merged %d interval(s) into existing species: %s',
                                added,
                                species_name,
                            )
                        else:
                            logger.info(
                                'No new intervals for existing species: %s',
                                species_name,
                            )
                        self._update_num_intervals(existing_id)

                self._store_record(
                    dataset,
                    records[start:index],
                    self._find_species_id(species_name),
                    intervals,
                )

            # Only adjacent records of the same composition are candidates.
            # A shared boundary does not establish first-order coexistence.
            self.conn.execute(
                """
                WITH ordered AS (
                    SELECT *, lag(id) OVER (ORDER BY source_line) AS prior
                    FROM phase_records WHERE dataset=?
                )
                INSERT INTO phase_transitions(lower_id, upper_id, temperature, kind)
                SELECT a.id,b.id,l.temp_max,'undetermined'
                FROM ordered b JOIN phase_records a ON a.id=b.prior
                JOIN phase_intervals l ON l.record_id=a.id
                JOIN phase_intervals r ON r.record_id=b.id AND r.ordinal=1
                WHERE a.phase_code>0 AND b.phase_code>0
                AND a.composition=b.composition AND a.composition!=''
                AND l.temp_max=r.temp_min
                AND l.ordinal=(SELECT MAX(ordinal) FROM phase_intervals
                               WHERE record_id=a.id)
                ON CONFLICT DO NOTHING
            """,
                (dataset,),
            )
            if dataset == _GLENN_DATASET:
                self.conn.executemany(
                    """
                    UPDATE phase_transitions SET kind='first_order', pressure_pa=101325,
                        evidence=? WHERE temperature=?
                        AND lower_id IN (SELECT id FROM phase_records
                            WHERE dataset=? AND name=?)
                        AND upper_id IN (SELECT id FROM phase_records
                            WHERE dataset=? AND name=?)
                    """,
                    [
                        (
                            f'https://janaf.nist.gov/tables/{ref}.html'
                            if not ref.startswith('NASA/')
                            else ref,
                            temp,
                            dataset,
                            low,
                            dataset,
                            high,
                        )
                        for low, high, temp, ref in _TRANSITIONS
                    ],
                )
            if not (species_count or existing_count or reference_only):
                raise ValueError(f'No species records after line {records[1][0]}')

            self.cursor.execute(
                'UPDATE file_metadata SET total_species = '
                '(SELECT COUNT(*) FROM species) WHERE id = 1'
            )
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

        logger.info('=' * 70)
        logger.info('New species loaded: %d', species_count)
        logger.info('Already existing: %d', existing_count)
        logger.info('Reference-only records: %d', reference_only)
        logger.info('Database: %s', self.db_file)
