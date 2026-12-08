"""
Visitas que podem ocorrer várias vezes (Não Programada, CT) nos eventos eventos_nao_progra_arm_1 e contato_telefonico_arm_1.

Uma instância REDCap = uma visita PoloTrial, mesmo que duas caiam na mesma data.
O vínculo fica em state_store; mudar a data no REDCap corrige a mesma visita. Sem vínculo:
  1. visita com o mesmo nome e data, não usada por outra instância -> vincula
  2. visita com o mesmo nome, sem data e não usada                 -> preenche
  3. caso contrário                                                -> cria nova visita
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from integracao_impact import state_store
from integracao_impact.config import config
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import (
    alert_if_visit_done,
    get_participant_info,
    mark_visit_done,
    sync_visit_content,
    visit_not_performed,
)
from integracao_impact.utils import first_filled, normalize, to_iso_date
from integracao_impact.visits_catalog import VisitConfig

logger = logging.getLogger(__name__)


def sync_repeatable_visit(
    *,
    record_id: str,
    visit_config: VisitConfig,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
    repeat_instance: str | None = None,
) -> None:
    label = f"{visit_config.polotrial_visit_name}#{repeat_instance or 1}"
    visit_key = f"{visit_config.redcap_event_name}|{visit_config.instrument or ''}|{repeat_instance or 1}"
    payload = redcap.export_record_eav(
        record_id, visit_config.redcap_event_name, repeat_instance=repeat_instance
    )

    if visit_config.required_field:
        value = payload.get(visit_config.required_field)
        if normalize(value or "") != normalize(visit_config.required_value or ""):
            logger.info("%s: %s=%r; visit not performed, skipping", label, visit_config.required_field, value)
            return

    if visit_not_performed(payload):
        logger.info("%s: VISIT NOT PERFORMED (visita_realizada = Não) for record %s; not synced", label, record_id)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
            visit_key=visit_key,
            reason="is not performed in REDCap (visita_realizada = Não)",
        )
        return

    visit_date = to_iso_date(first_filled(payload, visit_config.date_fields))
    if not visit_date:
        logger.info("%s: date fields %s empty; skipping", label, visit_config.date_fields)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
            visit_key=visit_key,
        )
        return

    info = get_participant_info(record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname)
    visit = _find_or_create_visit(
        polotrial=polotrial,
        co_participante=info["co_participante"],
        co_protocolo=info["co_protocolo"],
        nome_tarefa=visit_config.polotrial_visit_name,
        visit_date=visit_date,
        visit_key=visit_key,
        label=label,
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


def _find_or_create_visit(
    *,
    polotrial: PoloTrialClient,
    co_participante: int,
    co_protocolo: int,
    nome_tarefa: str,
    visit_date: str,
    visit_key: str,
    label: str,
) -> Dict[str, Any]:
    visits = [
        v for v in polotrial.list_participant_visits(co_participante=co_participante)
        if v.get("nome_tarefa") == nome_tarefa
    ]
    scope = state_store.scope_of(polotrial)
    links = state_store.get_visit_links(scope, co_participante)
    linked = next((v for v in visits if int(v["id"]) == links.get(visit_key)), None)
    if linked:
        return linked

    taken = {visit_id for key, visit_id in links.items() if key != visit_key}
    free = [v for v in visits if int(v["id"]) not in taken]
    found = next((v for v in free if str(v.get("data_realizada") or "")[:10] == visit_date), None) \
        or next((v for v in free if not v.get("data_realizada")), None)
    if found:
        logger.info("%s: linking to existing visit id=%s", label, found["id"])
        state_store.save_visit_link(scope, co_participante, visit_key, int(found["id"]))
        return found

    template = visits[0] if visits else None
    new_visit = {
        "co_participante": co_participante,
        "co_protocolo": co_protocolo,
        "nome_tarefa": nome_tarefa,
        "data_estimada": visit_date,   # API exige data_estimada na criação
        "data_realizada": visit_date,
        "status": config.VISIT_STATUS_DONE,
    }
    if template and template.get("co_tarefa") is not None:
        new_visit["co_tarefa"] = template["co_tarefa"]
    created = polotrial.create_participant_visit(new_visit)
    if int(created["id"]) in {int(v["id"]) for v in visits}:
        raise RuntimeError(f"{label}: PoloTrial did not create a new visit (returned existing id={created['id']})")
    logger.info("%s: visit created id=%s", label, created["id"])

    _ensure_procedures(
        polotrial=polotrial,
        visit_id=int(created["id"]),
        co_protocolo=co_protocolo,
        template_visit_id=int(template["id"]) if template else None,
        label=label,
    )
    state_store.save_visit_link(scope, co_participante, visit_key, int(created["id"]))
    return created


def _ensure_procedures(
    *,
    polotrial: PoloTrialClient,
    visit_id: int,
    co_protocolo: int,
    template_visit_id: int | None,
    label: str,
) -> None:
    """Se a API criou a visita sem procedimentos, copia os da visita modelo (mesmo nome).

    Fallback (comportamento do IMOX): todos os procedimentos do protocolo.
    """
    if polotrial.list_participant_visit_procedures(co_participante_visita=visit_id):
        return
    procedures: List[Dict[str, Any]] = []
    if template_visit_id:
        procedures = polotrial.list_participant_visit_procedures(co_participante_visita=template_visit_id)
    if not procedures:
        procedures = polotrial.list_protocol_procedures(co_protocolo=co_protocolo)
    logger.info("%s: linking %d procedure(s) to new visit %s", label, len(procedures), visit_id)
    for proc in procedures:
        proc_id = proc.get("co_protocolo_procedimento", proc.get("id"))
        if proc_id is not None:
            polotrial.create_participant_visit_procedure(
                {"co_participante_visita": visit_id, "co_protocolo_procedimento": proc_id}
            )
