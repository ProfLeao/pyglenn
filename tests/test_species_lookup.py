"""Check species identity independently of the order of query results."""

import pytest

from pyglenn import ThermochemicalCalculator


@pytest.mark.parametrize(
    'pair', [('CO', 'Co'), ('CO+', 'Co+'), ('CS', 'Cs'), ('CS2', 'Cs2'), ('SN', 'Sn')]
)
def test_exact_gas_lookup(pair: tuple[str, str]) -> None:
    with ThermochemicalCalculator() as calc:
        for name in pair:
            # Existing positional calls still match both capitalizations.
            default = calc.get_available_species(name, True, 'gas')
            assert {s.name for s in default} == set(pair)
            assert default == calc.get_available_species(
                name, True, 'gas', case_sensitive=False
            )
            matches = calc.get_available_species(
                name, exact_match=True, phase_detail='gas', case_sensitive=True
            )
            assert [s.name for s in matches] == [name]


def test_case_sensitive_substrings() -> None:
    with ThermochemicalCalculator() as calc:
        matches = calc.get_available_species(
            'Co', phase_detail='gas', case_sensitive=True
        )
        assert matches[0].name == 'Co'
        assert 'Co+' in {s.name for s in matches}
        assert all(
            s.phase_detail == 'gas' and ('Co' in s.name or 'Co' in s.formula)
            for s in matches
        )
        assert not calc.get_available_species('Co', True, 'liquid', case_sensitive=True)
        assert not calc.get_available_species('co', True, case_sensitive=True)
        assert not calc.get_available_species('missing-species', case_sensitive=True)


def test_catalog_identity() -> None:
    with ThermochemicalCalculator() as calc:
        catalog = calc.get_available_species()
        assert len(catalog) == 2035
        for record in catalog:
            matches = calc.get_available_species(
                record.name,
                exact_match=True,
                phase_detail=record.phase_detail,
                case_sensitive=True,
            )
            assert [s.id for s in matches] == [record.id], (
                record.name,
                record.phase_detail,
            )
