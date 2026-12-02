"""
Handler genérico: visitas agendadas que só precisam de data + procedimentos (V3, V4, PKs).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import (
    alert_if_visit_done,
    find_visit,
    visit_not_performed,
    get_participant_info,
    mark_visit_done,
    sync_visit_content,
)
from integracao_impact.utils import first_filled
from integracao_impact.visits_catalog import VisitConfig

logger = logging.getLogger(__name__)


def sync_generic_visit(
    *,
    record_id: str,
    visit_config: VisitConfig,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
) -> Optional[Dict[str, Any]]:
    """Sincroniza a visita. Retorna o payload REDCap usado, ou None se ainda sem data."""
    label = visit_config.polotrial_visit_name
    payload = redcap.export_record_eav(record_id, visit_config.redcap_event_name)

    if visit_not_performed(payload):
        logger.info("%s: VISIT NOT PERFORMED (visita_realizada = Não) for record %s; not synced", label, record_id)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
            reason="is not performed in REDCap (visita_realizada = Não)",
        )
        return None

    visit_date = first_filled(payload, visit_config.date_fields)
    if not visit_date:
        logger.info("%s: date fields %s empty; skipping", label, visit_config.date_fields)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
        )
        return None

    info = get_participant_info(record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname)
    visit = find_visit(
        polotrial=polotrial,
        co_participante=info["co_participante"],
        nome_tarefa=visit_config.polotrial_visit_name,
    )
    visit_id = mark_visit_done(polotrial=polotrial, visit=visit, visit_date=visit_date, label=label)

    sync_visit_content(
        polotrial=polotrial,
        participante_visita_id=visit_id,
        co_protocolo=info["co_protocolo"],
        redcap_payload=payload,
        procedures_map=visit_config.procedures_map,
        executor_configs=visit_config.executor_configs,
        label=label,
    )
    logger.info("%s: sync completed for record %s", label, record_id)
    return payload
