"""
V1 (Triagem): cria voluntário e participante no PoloTrial e preenche a VS/V1.

Única visita que CRIA registros; as demais pressupõem que a V1 já rodou.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from integracao_impact.config import config
from integracao_impact.mappings.gender_maps import GENDER_MAPPING
from integracao_impact.mappings.site_maps import site_code_for
from integracao_impact.mappings.status_maps import STATUS_CODE_MAPPING
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient
from integracao_impact.sync_engine import (
    alert_if_visit_done,
    find_visit,
    get_protocol_id,
    mark_visit_done,
    sync_visit_content,
    visit_not_performed,
)
from integracao_impact.utils import first_filled, map_value, normalize, to_iso_date
from integracao_impact.visits_catalog import VisitConfig

logger = logging.getLogger(__name__)


def sync_v1_screening(
    *,
    record_id: str,
    visit_config: VisitConfig,
    redcap: RedcapClient,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
) -> None:
    label = visit_config.polotrial_visit_name
    payload = redcap.export_record_eav(record_id, visit_config.redcap_event_name)

    if visit_not_performed(payload):
        logger.info("%s: VISIT NOT PERFORMED (visita_realizada = Não) for record %s; not synced", label, record_id)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
            reason="is not performed in REDCap (visita_realizada = Não)",
        )
        return

    visit_date = first_filled(payload, visit_config.date_fields)
    # Data de inclusão = data da visita na demografia; se vazia, a data da visita V1
    inclusion_date = to_iso_date(payload.get(config.DT_INCLUSAO)) or to_iso_date(visit_date)
    if not inclusion_date:
        logger.info("%s: no demographics/visit date yet for record %s; skipping", label, record_id)
        alert_if_visit_done(
            record_id=record_id, polotrial=polotrial, protocol_nickname=protocol_nickname,
            nome_tarefa=visit_config.polotrial_visit_name, label=label,
        )
        return

    # 1. Voluntário
    co_voluntario = _ensure_volunteer(record_id, payload, inclusion_date, polotrial)
    if co_voluntario is None:
        return

    # 2. Protocolo e braço de triagem
    co_protocolo = get_protocol_id(polotrial, protocol_nickname, record_id)
    co_braco = _find_arm_id(polotrial, co_protocolo, config.SCREENING_ARM_NAME)

    # 3. Participante
    participant = polotrial.find_participant(co_voluntario=co_voluntario, co_protocolo=co_protocolo)
    created_now = participant is None
    if created_now:
        participant = polotrial.create_participant({
            "co_voluntario": co_voluntario,
            "co_protocolo": co_protocolo,
            "data_inclusao": inclusion_date,
            "id_participante": record_id,
            "numero_de_screening": record_id,
            "status_participante": (
                map_value(STATUS_CODE_MAPPING, payload.get(config.PARTICIPANT_STATUS))
                or config.INITIAL_PARTICIPANT_STATUS
            ),
            "co_braco": co_braco,
            "atualizar_agenda": "1",
            "apagar_visitas_pendentes": "0",
        })
        logger.info("%s: participant created id=%s", label, participant["id"])
    co_participante = int(participant["id"])

    # 4. Visita VS/V1 (aguarda a agenda quando o participante acabou de ser criado)
    if not visit_date:
        logger.info("%s: participant ready; visit date still empty", label)
        return
    visit = find_visit(
        polotrial=polotrial,
        co_participante=co_participante,
        nome_tarefa=visit_config.polotrial_visit_name,
        wait=created_now,
    )
    visit_id = mark_visit_done(polotrial=polotrial, visit=visit, visit_date=visit_date, label=label)

    # 5. Procedimentos + executor
    sync_visit_content(
        polotrial=polotrial,
        participante_visita_id=visit_id,
        co_protocolo=co_protocolo,
        redcap_payload=payload,
        procedures_map=visit_config.procedures_map,
        executor_configs=visit_config.executor_configs,
        label=label,
    )

    # 6. Data de inclusão: se mudou no REDCap, muda no PoloTrial
    current = str(participant.get("data_inclusao") or "")[:10]
    if not created_now and current and current != inclusion_date:
        polotrial.update_participant(co_participante, {"data_inclusao": inclusion_date})
        logger.warning("%s: INCLUSION DATE CHANGED for record %s: %s -> %s", label, record_id, current, inclusion_date)
    logger.info("%s: sync completed for record %s", label, record_id)


def _ensure_volunteer(
    record_id: str,
    payload: Dict[str, Any],
    inclusion_date: str,
    polotrial: PoloTrialClient,
) -> Optional[int]:
    existing = polotrial.find_volunteer_by_name(record_id)

    # A demografia é obrigatória: sem ela o voluntário (e o participante) não é criado.
    missing = [f for f in (config.INICIAIS, config.DT_NASCIMENTO, config.GENERO)
               if not str(payload.get(f) or "").strip()]
    if missing:
        logger.warning("V1: DEMOGRAPHICS MISSING for record %s: %s", record_id, missing)
        return int(existing["id"]) if existing else None

    volunteer_payload = build_volunteer_payload(record_id, payload, inclusion_date)
    if not volunteer_payload["sexo"]:
        logger.warning("V1: unmapped volunteer field 'sexo' for record %s", record_id)

    if existing:
        _update_volunteer(existing, volunteer_payload, polotrial)
        return int(existing["id"])

    created = polotrial.create_volunteer(volunteer_payload)
    logger.info("V1: volunteer created for record %s -> id=%s", record_id, created["id"])
    return int(created["id"])


def build_volunteer_payload(record_id: str, payload: Dict[str, Any], inclusion_date: str) -> Dict[str, Any]:
    """Corpo do POST /voluntarios (usado pela sincronização e pelo --show-payload da CLI)."""
    return {
        "nome": record_id,
        "iniciais": str(payload.get(config.INICIAIS) or "").strip(),
        "data_nascimento": to_iso_date(payload.get(config.DT_NASCIMENTO)) or "",
        "sexo": map_value(GENDER_MAPPING, payload.get(config.GENERO)),
        "data_inclusao": inclusion_date,
        "centro": site_code_for(record_id),
        "contatos": config.VOLUNTEER_PLACEHOLDER_CONTACT,
    }


def preview_volunteer_payload(record_id: str, redcap: RedcapClient) -> Dict[str, Any]:
    """Monta o corpo do POST /voluntarios a partir do REDCap, sem chamar o PoloTrial."""
    payload = redcap.export_record_eav(record_id, config.V1_EVENT_NAME)
    visit_date = first_filled(payload, config.VISIT_DATE_FIELDS_MEDICO)
    inclusion_date = to_iso_date(payload.get(config.DT_INCLUSAO)) or to_iso_date(visit_date) or ""
    return build_volunteer_payload(record_id, payload, inclusion_date)


def _update_volunteer(existing: Dict[str, Any], wanted: Dict[str, Any], polotrial: PoloTrialClient) -> None:
    """O REDCap é o documento fonte: corrige no PoloTrial os dados do voluntário que mudaram."""
    changes = {
        k: wanted[k] for k in ("iniciais", "data_nascimento", "sexo", "data_inclusao")
        if k in existing and wanted[k] and _comparable(existing[k], k) != wanted[k]
    }
    if changes:
        polotrial.update_volunteer(int(existing["id"]), {"nome": wanted["nome"], **changes})
        logger.warning("V1: VOLUNTEER UPDATED id=%s fields=%s", existing["id"], sorted(changes))


def _comparable(value: Any, key: str) -> str:
    text = str(value or "").strip()
    return text[:10] if key.startswith("data_") else text


def _find_arm_id(polotrial: PoloTrialClient, co_protocolo: int, arm_name: str) -> int:
    arms = polotrial.list_arms(co_protocolo)
    wanted = normalize(arm_name)
    match = next((a for a in arms if normalize(a.get("nome", "")) == wanted), None)
    if not match:
        raise RuntimeError(
            f"Arm {arm_name!r} not found for protocol {co_protocolo}. "
            f"Available: {[a.get('nome') for a in arms]}"
        )
    return int(match["id"])
