"""Resolve a single catalog record for a scientific comparison."""

from pyglenn import SpeciesInfo, ThermochemicalCalculator


def audit_species(
    calc: ThermochemicalCalculator, name: str, phase: str
) -> SpeciesInfo:
    """Match the reference phase, which groups solids and liquids as condensed."""
    candidates = calc.get_available_species(name, exact_match=True, case_sensitive=True)
    matches = [s for s in candidates if s.phase == phase]
    if len(matches) != 1:
        raise ValueError(
            f'Expected one record for {name!r} in phase {phase!r}, found {len(matches)}'
        )
    return matches[0]
