"""
Atualização do status do participante.

Identificado pelo formulário (existe em um único evento). O REDCap é o documento fonte:
se o status muda lá, é atualizado em /participantes.

"""
from __future__ import annotations

import logging

from integracao_impact.config import config
from integracao_impact.mappings.status_maps import STATUS_CODE_MAPPING
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import get_participant_info
from integracao_impact.utils import map_value

logger = logging.getLogger(__name__)


def is_enabled() -> bool:
    return bool(config.PARTICIPANT_STATUS_INSTRUMENT and config.PARTICIPANT_STATUS)


def sync_participant_status_update(
    *,
    record_id: str,
    event_name: str,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
) -> None:
    payload = redcap.export_record_eav(record_id, event_name)
    raw_status = str(payload.get(config.PARTICIPANT_STATUS) or "").strip()
    if not raw_status:
        logger.info("Status: empty for record %s; skipping", record_id)
        return
    status_code = map_value(STATUS_CODE_MAPPING, raw_status)
    if not status_code:
        logger.warning("Status: no PoloTrial mapping for %r (record %s)", raw_status, record_id)
        return

    info = get_participant_info(record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname)
    current = str(polotrial.get_participant(info["co_participante"]).get("status_participante", ""))
    if current == status_code:
        logger.info("Status: already %s for record %s", status_code, record_id)
        return
    polotrial.update_participant(info["co_participante"], {"status_participante": status_code})
    logger.info("Status: record %s updated %s -> %s", record_id, current, status_code)
