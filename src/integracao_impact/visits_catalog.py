"""
Catálogo de visitas: evento REDCap (+ instrumento) -> visita PoloTrial.

Para adicionar/ajustar uma visita, edite apenas este arquivo.
Grade evento x instrumento: "Impact _ REDCap.pdf", página 1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from integracao_impact.config import config as c
from integracao_impact.mappings.procedures_maps import PROCEDURES_MAP

# Handlers disponíveis (ver dispatch.py)
HANDLER_V1 = "v1_screening"
HANDLER_V2 = "v2_randomization"
HANDLER_GENERIC = "generic"
HANDLER_REPEATABLE = "repeatable"   # pode ocorrer várias vezes (VNP, CT)

# TCLE: médico responsável pelo consentimento (V1). TODO(validar): nome igual ao cadastro em /pessoas?
TCLE_EXECUTOR = {
    "field": "consentimento_q18",
    "date_field": "consentimento_9",
    "procedure_pattern": r"Termo\s+de\s+Consentimento",
}

# Consulta Médica: o REDCap orienta preencher o nome conforme cadastrado no PoloTrial
CONSULTA_EXECUTOR = {
    "field": "mod_medico_executor",
    "date_field": "mod_medico_dt_cm",
    "procedure_pattern": r"Consulta\s+M[eé]dica",
}


@dataclass(frozen=True)
class VisitConfig:
    redcap_event_name: str
    polotrial_visit_name: str
    handler: str
    # Campos de data da visita, em ordem de preferência
    date_fields: List[str]
    procedures_map: List[Dict[str, Any]] = field(default_factory=lambda: PROCEDURES_MAP)
    # Se definido, só formulários deste instrumento disparam a visita
    instrument: Optional[str] = None
    # Visita só é sincronizada se payload[required_field] == required_value (rótulo REDCap)
    required_field: Optional[str] = None
    required_value: Optional[str] = None
    executor_configs: Tuple[Dict[str, str], ...] = ()


VISITS_CATALOG: List[VisitConfig] = [
    # --- Visitas presenciais (módulo médico + coordenação) ---
    VisitConfig(c.V1_EVENT_NAME, c.V1_POLOTRIAL_EVENT_NAME, HANDLER_V1,
                c.VISIT_DATE_FIELDS_MEDICO, executor_configs=(TCLE_EXECUTOR, CONSULTA_EXECUTOR)),
    VisitConfig(c.V2_EVENT_NAME, c.V2_POLOTRIAL_EVENT_NAME, HANDLER_V2, c.VISIT_DATE_FIELDS_MEDICO,
                executor_configs=(CONSULTA_EXECUTOR,)),
    VisitConfig(c.V3_EVENT_NAME, c.V3_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_MEDICO,
                executor_configs=(CONSULTA_EXECUTOR,)),
    VisitConfig(c.V4_EVENT_NAME, c.V4_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_MEDICO,
                executor_configs=(CONSULTA_EXECUTOR,)),

    # --- Coletas PK (apenas módulo de coordenação) ---
    VisitConfig(c.PK_W1_EVENT_NAME, c.W1_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W2_EVENT_NAME, c.W2_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W3_EVENT_NAME, c.W3_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W4_EVENT_NAME, c.W4_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W8_EVENT_NAME, c.W8_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W16_EVENT_NAME, c.W16_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),
    VisitConfig(c.PK_W20_EVENT_NAME, c.W20_POLOTRIAL_EVENT_NAME, HANDLER_GENERIC, c.VISIT_DATE_FIELDS_COORDENACAO),

    # --- Evento não programado: roteado pelo instrumento salvo ---
    VisitConfig(c.NP_EVENT_NAME, c.VNP_POLOTRIAL_EVENT_NAME, HANDLER_REPEATABLE,
                ["mod_medico_dt_visita"], instrument=c.INSTRUMENT_MEDICO,
                executor_configs=(CONSULTA_EXECUTOR,)),

    # --- Contato telefônico: evento próprio, repetível ---
    VisitConfig(c.CT_EVENT_NAME, c.CT_POLOTRIAL_EVENT_NAME, HANDLER_REPEATABLE,
                ["mod_ct_dt_visita"], instrument=c.INSTRUMENT_CONSULTA_TELEFONICA,
                required_field="mod_ct_rev_1", required_value="Sim"),
]

# Eventos fora do catálogo (ex.: pk_t0, pk_12, sem instrumentos no REDCap) são ignorados sem erro.


def find_visit_config(event_name: str, instrument: str | None) -> Optional[VisitConfig]:
    """Configuração para (evento, instrumento). Instrumento específico tem prioridade."""
    instrument = (instrument or "").strip()
    candidates = [v for v in VISITS_CATALOG if v.redcap_event_name == event_name]
    for v in candidates:
        if v.instrument and v.instrument == instrument:
            return v
    return next((v for v in candidates if v.instrument is None), None)
