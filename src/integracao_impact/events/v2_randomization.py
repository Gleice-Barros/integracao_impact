"""
V2 (Baseline/Randomização). Estrutura baseada na V2 do IMOX.

Passos:
    1. Exporta o REDCap do evento V2.
    2. Visita não realizada (visita_realizada = Não): só alerta e para.
    3. Localiza o voluntário no PoloTrial (a V1 precisa ter rodado).
    4. Localiza o protocolo pelo centro (DAG do record_id, mappings/site_maps.py).
    5. Localiza o participante.
    6. Marca a visita VR/V2: data_realizada + status realizado.
    7. Envia a data dos procedimentos.
    8. Vincula os executores (TCLE e Consulta Médica).
    9. Randomização: data_randomizacao, no mesmo PUT de co_braco + atualizar_agenda.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from integracao_impact.config import config
from integracao_impact.mappings.site_maps import site_code_for
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import (
    alert_if_visit_done,
    find_visit,
    mark_visit_done,
    sync_visit_content,
    visit_not_performed,
)
from integracao_impact.utils import first_filled, map_value, normalize, to_iso_date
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
    label = visit_config.polotrial_visit_name

    # 1. REDCap (evento V2)
    redcap_payload = redcap.export_record_eav(record_id, visit_config.redcap_event_name)

    # 2. Visita não realizada: não marca nada, só alerta se o PoloTrial já tiver a visita realizada
    if visit_not_performed(redcap_payload):
        logger.info("%s: VISIT NOT PERFORMED (visita_realizada = Não) for record %s; not synced", label, record_id)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=label, label=label,
            reason="is not performed in REDCap (visita_realizada = Não)",
        )
        return

    # 3. Voluntário (só busca: a V2 pressupõe que a V1 já rodou)
    volunteer = polotrial.find_volunteer_by_name(record_id)
    if not volunteer:
        raise RuntimeError(
            f"V2: volunteer not found in PoloTrial for record_id={record_id}. Was V1 synced?"
        )
    co_voluntario = int(volunteer["id"])
    logger.info("V2: volunteer found: %s -> id=%s", record_id, co_voluntario)

    # 4. Protocolo do centro
    site_code = site_code_for(record_id)
    protocol = polotrial.get_protocol(co_centro=site_code, apelido_protocolo=protocol_nickname)
    if not protocol:
        raise RuntimeError(f"V2: protocol {protocol_nickname!r} not found for site {site_code}")
    co_protocolo = int(protocol["id"])
    logger.info("V2: protocol found: id=%s (site=%s)", co_protocolo, site_code)

    # 5. Participante (só busca)
    participant = polotrial.find_participant(co_voluntario=co_voluntario, co_protocolo=co_protocolo)
    if not participant:
        raise RuntimeError(
            f"V2: participant not found for volunteer={co_voluntario} protocol={co_protocolo}. Was V1 synced?"
        )
    co_participante = int(participant["id"])
    logger.info("V2: participant found: id=%s", co_participante)

    # 6. Visita VR/V2
    visit_date = first_filled(redcap_payload, visit_config.date_fields)
    if not visit_date:
        logger.info("%s: date fields %s empty; visit not synced", label, visit_config.date_fields)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=label, label=label,
        )
    else:
        visit = find_visit(polotrial=polotrial, co_participante=co_participante, nome_tarefa=label)
        participante_visita_id = mark_visit_done(
            polotrial=polotrial, visit=visit, visit_date=visit_date, label=label
        )

        # 7 e 8. Procedimentos + executores
        sync_visit_content(
            polotrial=polotrial,
            participante_visita_id=participante_visita_id,
            co_protocolo=co_protocolo,
            redcap_payload=redcap_payload,
            procedures_map=visit_config.procedures_map,
            executor_configs=visit_config.executor_configs,
            label=label,
        )

    # 9. Randomização (independe da data da visita)
    _sync_randomization(
        record_id=record_id,
        redcap_payload=redcap_payload,
        participant=participant,
        co_protocolo=co_protocolo,
        polotrial=polotrial,
    )
    logger.info("V2: sync completed for record %s", record_id)


def _sync_randomization(
    *,
    record_id: str,
    redcap_payload: Dict[str, Any],
    participant: Dict[str, Any],
    co_protocolo: int,
    polotrial: PoloTrialClient,
) -> None:
    co_participante = int(participant["id"])
    randomization_date = to_iso_date(redcap_payload.get(config.DT_RANDOMIZACAO))
    if not randomization_date:
        logger.info("V2: %s empty for record %s; randomization not synced", config.DT_RANDOMIZACAO, record_id)
        # A randomização não pode ser apagada: só alerta, nada muda no PoloTrial
        if participant.get("data_randomizacao"):
            logger.error(
                "V2: PROTOCOL DEVIATION? record %s has no randomization date in REDCap, but is randomized in "
                "PoloTrial (%s). Notify the field team.", record_id, str(participant["data_randomizacao"])[:10],
            )
        return

    current_arm = int(participant.get("co_braco") or -1)
    target_arm = _target_arm_id(polotrial, co_protocolo, redcap_payload.get(config.RANDOMIZACAO)) or current_arm

    if target_arm == current_arm and str(participant.get("data_randomizacao") or "")[:10] == randomization_date:
        logger.info("V2: randomization already up to date for record %s", record_id)
        return

    # O PoloTrial exige co_braco + atualizar_agenda no mesmo PUT de data_randomizacao
    # (enviar a data sozinha retorna 404 "ParticipanteVisita not found!" - observado no IMOX).
    polotrial.update_participant(co_participante, {
        "co_braco": target_arm,
        "atualizar_agenda": "1",
        "data_randomizacao": randomization_date,
    })
    logger.info(
        "V2: participant %s randomized on %s (arm %s -> %s)",
        co_participante, randomization_date, current_arm, target_arm,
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
