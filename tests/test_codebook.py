"""
Garante que todo campo REDCap usado pela integração existe no codebook (docs/Impact_DataDictionary.csv).
Ao receber um codebook novo, substitua o CSV e rode `uv run pytest`.
"""
import csv
import re
from pathlib import Path

import pytest

from integracao_impact.config import config
from integracao_impact.mappings.gender_maps import GENDER_MAPPING
from integracao_impact.mappings.procedures_maps import PROCEDURES_MAP
from integracao_impact.mappings.status_maps import STATUS_CODE_MAPPING
from integracao_impact.utils import map_value
from integracao_impact.visits_catalog import VISITS_CATALOG

CODEBOOK = Path(__file__).resolve().parents[1] / "docs" / "Impact_DataDictionary.csv"


@pytest.fixture(scope="module")
def codebook():
    if not CODEBOOK.exists():
        pytest.skip("docs/ fica fora do git: copie Impact_DataDictionary.csv para rodar este teste")
    with CODEBOOK.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[1:]
    return {r[0]: r for r in rows}


def _choices(row):
    """'1, Feminino | 2, Masculino' -> [('1','Feminino'), ('2','Masculino')]"""
    return [tuple(p.strip() for p in c.split(",", 1)) for c in row[5].split("|") if "," in c]


def _used_fields():
    fields = set()
    for cfg in PROCEDURES_MAP:
        check = cfg.get("redcap_check_field") or []
        fields.update([check] if isinstance(check, str) else check)
        fields.update(f for f in [cfg.get("redcap_date_field")] if f)
    for v in VISITS_CATALOG:
        fields.update(v.date_fields)
        if v.required_field:
            fields.add(v.required_field)
        for executor in v.executor_configs:
            fields.update([executor["field"], executor["date_field"]])
    fields.update(f for f in [config.PARTICIPANT_STATUS] if f)
    fields.update([config.INICIAIS, config.DT_NASCIMENTO, config.GENERO,
                   config.RANDOMIZACAO, config.DT_INCLUSAO, config.DT_RANDOMIZACAO])
    return sorted(fields)


@pytest.mark.parametrize("field", _used_fields())
def test_field_exists_in_codebook(codebook, field):
    assert field in codebook, f"Campo {field!r} não existe no codebook"


def test_procedure_regexes_compile():
    for cfg in PROCEDURES_MAP:
        re.compile(cfg["procedure_name"])


@pytest.mark.parametrize("field,mapping", [
    (config.GENERO, GENDER_MAPPING),
])
def test_every_choice_is_mapped(codebook, field, mapping):
    for code, label in _choices(codebook[field]):
        assert map_value(mapping, code), f"{field}: código {code} sem mapeamento"
        assert map_value(mapping, label), f"{field}: rótulo {label!r} sem mapeamento"


def test_rules_with_yes_or_collected_choices_declare_positive_value(codebook):
    for cfg in PROCEDURES_MAP:
        check = cfg.get("redcap_check_field") or []
        for f in [check] if isinstance(check, str) else check:
            labels = [label for _, label in _choices(codebook[f])]
            expected = next((v for v in ("Sim", "Coletado") if v in labels), None)
            assert cfg.get("redcap_positive_value") == expected, f


def test_every_participant_status_is_mapped(codebook):
    assert codebook[config.PARTICIPANT_STATUS][1] == config.PARTICIPANT_STATUS_INSTRUMENT
    for code, label in _choices(codebook[config.PARTICIPANT_STATUS]):
        assert map_value(STATUS_CODE_MAPPING, code)
        assert map_value(STATUS_CODE_MAPPING, code) == map_value(STATUS_CODE_MAPPING, label)


def test_required_values_are_valid_choices(codebook):
    for v in VISITS_CATALOG:
        if v.required_field:
            labels = [label for _, label in _choices(codebook[v.required_field])]
            assert v.required_value in labels
