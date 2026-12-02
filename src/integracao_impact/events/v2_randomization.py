"""
V2 (Baseline/Randomização): visita + procedimentos + data_randomizacao (e braço, se configurado).
"""
from __future__ import annotations

import logging
from typing import Optional

from integracao_impact.config import config
from integracao_impact.events.generic_visit import sync_generic_visit
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import get_participant_info, get_protocol_id, visit_not_performed
from integracao_impact.utils import map_value, normalize, to_iso_date
from integracao_impact.visits_catalog import VisitConfig

logger = logging.getLogger(__name__)


def sync_v2_randomization(
    *,
    record_id: str,
    visit_config: VisitConfig,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
) -> None:
    payload = sync_generic_visit(
        record_id=record_id,
        visit_config=visit_config,
        redcap=redcap,
        polotrial=polotrial,
        protocol_nickname=protocol_nickname,
    )
    if payload is None:
        payload = redcap.export_record_eav(record_id, visit_config.redcap_event_name)
        if visit_not_performed(payload):
            return

    randomization_date = to_iso_date(payload.get(config.DT_RANDOMIZACAO))
    if not randomization_date:
        logger.info("V2: %s empty for record %s; randomization not synced", config.DT_RANDOMIZACAO, record_id)
        _alert_if_randomized(record_id, polotrial, protocol_nickname)
        return

    info = get_participant_info(record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname)
    participant = polotrial.get_participant(info["co_participante"])
    current_arm = int(participant.get("co_braco") or -1)
    target_arm = _target_arm_id(polotrial, info["co_protocolo"], payload.get(config.RANDOMIZACAO)) or current_arm

    if (
        target_arm == current_arm
        and str(participant.get("data_randomizacao") or "")[:10] == randomization_date
    ):
        logger.info("V2: randomization already up to date for record %s", record_id)
        return

    # O PoloTrial exige co_braco + atualizar_agenda no mesmo PUT de data_randomizacao
    # (enviar a data sozinha retorna 404 - comportamento observado no IMOX).
    polotrial.update_participant(info["co_participante"], {
        "co_braco": target_arm,
        "atualizar_agenda": "1",
        "data_randomizacao": randomization_date,
    })
    logger.info(
        "V2: participant %s randomized on %s (arm %s -> %s)",
        info["co_participante"], randomization_date, current_arm, target_arm,
    )


def _alert_if_randomized(record_id: str, polotrial: PoloTrialClient, protocol_nickname: str) -> None:
    """A randomização não pode ser apagada: alerta e não altera o PoloTrial."""
    volunteer = polotrial.find_volunteer_by_name(record_id)
    participant = volunteer and polotrial.find_participant(
        co_voluntario=int(volunteer["id"]), co_protocolo=get_protocol_id(polotrial, protocol_nickname)
    )
    if participant and participant.get("data_randomizacao"):
        logger.error(
            "V2: PROTOCOL DEVIATION? record %s has no randomization date in REDCap, but is randomized in PoloTrial "
            "(%s). Notify the field team.", record_id, str(participant["data_randomizacao"])[:10],
        )


def _target_arm_id(polotrial: PoloTrialClient, co_protocolo: int, randomization_value) -> Optional[int]:
    """Braço de destino pela randomização; None se RANDOMIZATION_ARMS não estiver configurado."""
    if not config.RANDOMIZATION_ARMS:
        return None
    arm_name = map_value(config.RANDOMIZATION_ARMS, randomization_value)
    if not arm_name:
        logger.warning("V2: randomization value %r not in RANDOMIZATION_ARMS", randomization_value)
        return None
    arms = polotrial.list_arms(co_protocolo)
    match = next((a for a in arms if normalize(a.get("nome", "")) == normalize(arm_name)), None)
    if not match:
        raise RuntimeError(f"V2: arm {arm_name!r} not found. Available: {[a.get('nome') for a in arms]}")
    return int(match["id"])
