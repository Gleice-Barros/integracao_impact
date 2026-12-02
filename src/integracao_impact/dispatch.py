"""
Roteia cada DET do REDCap (evento + instrumento) para o handler correto.
"""
from __future__ import annotations

import logging
import threading
from collections import defaultdict

from integracao_impact.config import config
from integracao_impact.events import status_update
from integracao_impact.events.generic_visit import sync_generic_visit
from integracao_impact.events.repeatable_visit import sync_repeatable_visit
from integracao_impact.events.v1_screening import sync_v1_screening
from integracao_impact.events.v2_randomization import sync_v2_randomization
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.visits_catalog import (
    HANDLER_GENERIC,
    HANDLER_REPEATABLE,
    HANDLER_V1,
    HANDLER_V2,
    find_visit_config,
)

logger = logging.getLogger(__name__)

# O REDCap dispara um DET por formulário salvo; vários podem chegar juntos para o mesmo
# participante. O lock por record_id evita criar voluntário/participante/visita em duplicidade.
_record_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
_locks_guard = threading.Lock()


def _lock_for(record_id: str) -> threading.Lock:
    with _locks_guard:
        return _record_locks[record_id]


def dispatch_event(
    *,
    record_id: str,
    event_name: str,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
    instrument: str | None = None,
    repeat_instance: str | None = None,
) -> str:
    """Processa um DET. Retorna o nome do handler executado ("ignored" se nenhum)."""
    record_id = record_id.strip()
    event_name = event_name.strip()
    instrument = (instrument or "").strip()

    lock = _lock_for(record_id)
    if lock.locked():
        logger.debug("Waiting: another DET of this record is being processed")
    with lock:
        return _dispatch_locked(
            record_id=record_id,
            event_name=event_name,
            instrument=instrument,
            repeat_instance=repeat_instance,
            redcap=redcap,
            polotrial=polotrial,
            protocol_nickname=protocol_nickname,
        )


def _dispatch_locked(*, record_id, event_name, instrument, repeat_instance, redcap, polotrial, protocol_nickname) -> str:
    common = dict(record_id=record_id, redcap=redcap, polotrial=polotrial, protocol_nickname=protocol_nickname)

    if (
        status_update.is_enabled()
        and instrument == config.PARTICIPANT_STATUS_INSTRUMENT
    ):
        status_update.sync_participant_status_update(event_name=event_name, **common)
        return "status"

    visit_config = find_visit_config(event_name, instrument)
    if visit_config is None:
        logger.info("DET ignored (no handler configured): event=%r instrument=%r record=%s", event_name, instrument, record_id)
        return "ignored"

    logger.info(
        "Dispatch: record=%s event=%s instrument=%s -> %s (%s)",
        record_id, event_name, instrument, visit_config.handler, visit_config.polotrial_visit_name,
    )
    if visit_config.handler == HANDLER_V1:
        sync_v1_screening(visit_config=visit_config, **common)
    elif visit_config.handler == HANDLER_V2:
        sync_v2_randomization(visit_config=visit_config, **common)
    elif visit_config.handler == HANDLER_GENERIC:
        sync_generic_visit(visit_config=visit_config, **common)
    elif visit_config.handler == HANDLER_REPEATABLE:
        sync_repeatable_visit(visit_config=visit_config, repeat_instance=repeat_instance, **common)
    else:
        raise RuntimeError(f"Unknown handler {visit_config.handler!r}")
    return visit_config.handler
