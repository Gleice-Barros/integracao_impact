"""
Funções reutilizáveis de sincronização REDCap -> PoloTrial.

Todos os handlers de visita (V1, V2, genéricas, não programadas) usam estas
funções; a lógica de cada passo existe em um único lugar.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

from integracao_impact import state_store
from integracao_impact.config import config
from integracao_impact.mappings.site_maps import site_code_for
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.utils import evaluate_rule, is_negative, to_iso_date

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# Participante
# -----------------------------------------------------------------------------
def get_protocol_id(polotrial: PoloTrialClient, protocol_nickname: str, record_id: str) -> int:
    site_code = site_code_for(record_id)
    protocol = polotrial.get_protocol(co_centro=site_code, apelido_protocolo=protocol_nickname)
    if not protocol:
        raise RuntimeError(f"Protocol {protocol_nickname!r} not found for site {site_code!r}")
    return int(protocol["id"])


def get_participant_info(
    *,
    record_id: str,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
) -> Dict[str, int]:
    """Localiza voluntário, protocolo e participante (criados pela V1).

    Returns: {"co_voluntario", "co_protocolo", "co_participante"}
    """
    volunteer = polotrial.find_volunteer_by_name(record_id)
    if not volunteer:
        raise RuntimeError(
            f"Volunteer not found in PoloTrial for record_id={record_id}. Was V1 synced?"
        )
    co_voluntario = int(volunteer["id"])
    co_protocolo = get_protocol_id(polotrial, protocol_nickname, record_id)

    participant = polotrial.find_participant(co_voluntario=co_voluntario, co_protocolo=co_protocolo)
    if not participant:
        raise RuntimeError(
            f"Participant not found for volunteer {co_voluntario} in protocol {co_protocolo}"
        )
    return {
        "co_voluntario": co_voluntario,
        "co_protocolo": co_protocolo,
        "co_participante": int(participant["id"]),
    }


# -----------------------------------------------------------------------------
# Visitas
# -----------------------------------------------------------------------------
def find_visit(
    *,
    polotrial: PoloTrialClient,
    co_participante: int,
    nome_tarefa: str,
    wait: bool = False,
) -> Dict[str, Any]:
    """Busca a visita pelo nome. Com wait=True, aguarda o PoloTrial gerar a agenda."""
    deadline = time.monotonic() + (config.AGENDA_WAIT_TIMEOUT_S if wait else 0)
    while True:
        visits = polotrial.list_participant_visits(co_participante=co_participante)
        logger.debug("Agenda of participant %s: %s", co_participante, [v.get("nome_tarefa") for v in visits])
        visit = next((v for v in visits if v.get("nome_tarefa") == nome_tarefa), None)
        if visit:
            return visit
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"Visit {nome_tarefa!r} not found for participant {co_participante}. "
                f"Available: {[v.get('nome_tarefa') for v in visits]}"
            )
        logger.info("Waiting for PoloTrial agenda (visit %r)...", nome_tarefa)
        time.sleep(config.AGENDA_WAIT_INTERVAL_S)


def mark_visit_done(
    *,
    polotrial: PoloTrialClient,
    visit: Dict[str, Any],
    visit_date: str,
    label: str,
) -> int:
    """Define data_realizada + status realizado (idempotente). Retorna o id da visita."""
    visit_id = int(visit["id"])
    iso_date = to_iso_date(visit_date)
    if not iso_date:
        raise ValueError(f"{label}: invalid visit date {visit_date!r}")

    current = polotrial.get_participant_visit(visit_id)
    if (
        str(current.get("data_realizada") or "")[:10] == iso_date
        and int(current.get("status") or -1) == config.VISIT_STATUS_DONE
    ):
        logger.info("%s: visit already up to date (id=%s)", label, visit_id)
        return visit_id

    polotrial.update_participant_visit(
        visit_id, {"data_realizada": iso_date, "status": config.VISIT_STATUS_DONE}
    )
    logger.info("%s: visit updated (id=%s, data_realizada=%s)", label, visit_id, iso_date)
    return visit_id


# -----------------------------------------------------------------------------
# Procedimentos
# -----------------------------------------------------------------------------
def load_visit_procedures(
    *,
    polotrial: PoloTrialClient,
    participante_visita_id: int,
    co_protocolo: int,
) -> pd.DataFrame:
    """Procedimentos da visita com a coluna `nome_procedimento_estudo` preenchida."""
    pvp_df = pd.DataFrame(
        polotrial.list_participant_visit_procedures(co_participante_visita=participante_visita_id)
    )
    if pvp_df.empty:
        return pd.DataFrame(columns=["id", "nome_procedimento_estudo", "data_executada"])

    if "dados_protocolo_procedimento" in pvp_df.columns:
        pvp_df["nome_procedimento_estudo"] = pvp_df["dados_protocolo_procedimento"].apply(
            lambda x: x.get("nome_procedimento_estudo") if isinstance(x, dict) else None
        )
    else:
        logger.warning("dados_protocolo_procedimento missing; joining with /protocolo_procedimento")
        proto_df = pd.DataFrame(polotrial.list_protocol_procedures(co_protocolo=co_protocolo))
        proto_df = proto_df[["id", "nome_procedimento_estudo"]].rename(
            columns={"id": "co_protocolo_procedimento"}
        )
        pvp_df = pvp_df.merge(proto_df, on="co_protocolo_procedimento", how="left")

    if "data_executada" not in pvp_df.columns:
        pvp_df["data_executada"] = None
    return pvp_df


def visit_not_performed(payload: Dict[str, Any]) -> bool:
    """Formulário "Status da visita" respondido como "Não" (visita não realizada)."""
    return is_negative(payload.get(config.VISITA_REALIZADA))


def alert_if_visit_done(
    *,
    record_id: str,
    polotrial: PoloTrialClient,
    protocol_nickname: str,
    nome_tarefa: str,
    label: str,
    visit_key: Optional[str] = None,
    reason: str = "has no visit date in REDCap",
) -> None:
    """Data da visita vazia (ou visita não realizada) no REDCap, mas visita realizada no PoloTrial: possível desvio de protocolo.

    Apenas alerta (o time de campo deve ser acionado); nada é alterado no PoloTrial.
    Com visit_key (visitas repetíveis), confere só a visita vinculada àquela instância.
    """
    volunteer = polotrial.find_volunteer_by_name(record_id)
    if not volunteer:
        return
    participant = polotrial.find_participant(
        co_voluntario=int(volunteer["id"]), co_protocolo=get_protocol_id(polotrial, protocol_nickname, record_id)
    )
    if not participant:
        return
    participant_id = int(participant["id"])
    visits = [
        v for v in polotrial.list_participant_visits(co_participante=participant_id)
        if v.get("nome_tarefa") == nome_tarefa and v.get("data_realizada")
    ]
    if visit_key is not None:
        linked = state_store.get_visit_links(state_store.scope_of(polotrial), participant_id).get(visit_key)
        visits = [v for v in visits if int(v["id"]) == linked]
    for v in visits:
        logger.error(
            "%s: PROTOCOL DEVIATION? record %s %s, but PoloTrial visit id=%s is done (%s). "
            "Notify the field team.", label, record_id, reason, v["id"], str(v["data_realizada"])[:10],
        )


def sync_procedures(
    *,
    procedures_df: pd.DataFrame,
    procedures_map: List[Dict[str, Any]],
    redcap_payload: Dict[str, Any],
    polotrial: PoloTrialClient,
    label: str,
) -> int:
    """Deixa data_executada igual ao REDCap (documento fonte). Retorna o total de datas enviadas.

    - realizado no REDCap: envia a data, se o procedimento ainda não tiver data no PoloTrial
    - data diferente já lançada: NÃO corrige (Financeiro); alerta DATE DIFFERS
    - não realizado ou vazio no REDCap: NUNCA apaga no PoloTrial (pode haver fatura do Financeiro);
      alerta MANUAL CLEAR NEEDED para que a equipe avalie e apague à mão
    """
    if procedures_df.empty:
        logger.warning("%s: visit has no procedures in PoloTrial", label)
        return 0

    scope = state_store.scope_of(polotrial)
    procedures_df = procedures_df.sort_values("id")  # ordem estável entre execuções
    names = procedures_df["nome_procedimento_estudo"].astype(str)
    unmatched = [
        n for n in names
        if not any(re.search(c["procedure_name"], n, re.IGNORECASE) for c in procedures_map)
    ]
    if unmatched:
        logger.warning(
            "%s: UNMAPPED PROCEDURES (not synced - add to procedures_maps.py): %s", label, unmatched
        )

    # Regras com o mesmo nome são alternativas do mesmo procedimento (ex.: Testosterona 1a/1b)
    rules_by_pattern: Dict[str, List[Dict[str, Any]]] = {}
    for rule in procedures_map:
        rules_by_pattern.setdefault(rule["procedure_name"], []).append(rule)

    claimed: set[int] = set()
    sent = same = manual = 0
    for pattern, rules in rules_by_pattern.items():
        matches = procedures_df[
            names.str.contains(pattern, regex=True, na=False, flags=re.IGNORECASE)
            & ~procedures_df["id"].isin(claimed)
        ]
        if matches.empty:
            continue
        proc = matches.iloc[0]
        name, procedure_id = proc["nome_procedimento_estudo"], int(proc["id"])
        claimed.add(procedure_id)
        if len(matches) > 1:
            logger.warning(
                "%s: pattern %r matched %d procedures; using first (%s)", label, pattern, len(matches), name
            )

        rules = [r for r in rules if r.get("redcap_check_field") and r.get("redcap_date_field")]
        if not rules:  # mapeamento sem campo REDCap (ex.: Reembolso)
            logger.debug("%s: NOT SENT %r: rule has no REDCap field", label, name)
            continue
        results = [evaluate_rule(r, redcap_payload) for r in rules]
        outcome, iso_date, reason = min(
            results, key=lambda r: ("send", "missing", "invalid", "no", "blank").index(r[0])
        )
        current = proc["data_executada"]
        current = "" if pd.isna(current) else str(current)[:10]

        if outcome == "send":
            if current == iso_date:
                same += 1
                continue
            if current:
                # Decisão C11: data já lançada não é corrigida (pode haver invoice do Financeiro)
                logger.warning(
                    "%s: DATE DIFFERS %r (id=%s): PoloTrial %s, REDCap %s. Not changed: check with Finance.",
                    label, name, procedure_id, current, iso_date,
                )
                manual += 1
                continue
            polotrial.update_participant_visit_procedure(procedure_id, {"data_executada": iso_date})
            state_store.save_sent_date(scope, procedure_id, iso_date)
            logger.info("%s: procedure %r (id=%s) data_executada=%s", label, name, procedure_id, iso_date)
            sent += 1
            continue

        if outcome == "invalid":
            logger.error("%s: INVALID DATE %r: %s", label, name, reason)
            continue
        logger.log(
            logging.WARNING if outcome == "missing" else logging.DEBUG, "%s: NOT SENT %r: %s", label, name, reason
        )
        if current and (outcome == "no" or state_store.get_sent_date(scope, procedure_id) == current):
            logger.warning(
                "%s: MANUAL CLEAR NEEDED %r (id=%s) has %s in PoloTrial, but REDCap: %s. "
                "Check with Finance before clearing it in PoloTrial.", label, name, procedure_id, current, reason,
            )
            manual += 1

    logger.info(
        "%s: SUMMARY procedures total=%d sent=%d already_dated=%d manual_clear=%d not_sent=%d unmapped=%d",
        label, len(names), sent, same, manual, len(names) - sent - same, len(unmatched),
    )
    return sent


def sync_executor(
    *,
    procedures_df: pd.DataFrame,
    redcap_payload: Dict[str, Any],
    executor_config: Optional[Dict[str, str]],
    polotrial: PoloTrialClient,
    label: str,
) -> None:
    """Vincula o executor (pessoa PoloTrial) a um procedimento da visita.

    executor_config: {"field": campo com o nome, "date_field": data, "procedure_pattern": regex}
    """
    if not executor_config or procedures_df.empty:
        return
    executor_name = str(redcap_payload.get(executor_config["field"]) or "").strip()
    data_realizada = to_iso_date(redcap_payload.get(executor_config["date_field"]))
    if not executor_name or not data_realizada:
        log = logger.warning if bool(executor_name) != bool(data_realizada) else logger.info
        log(
            "%s: executor NOT SENT: %s filled=%s, %s filled=%s", label,
            executor_config["field"], bool(executor_name), executor_config["date_field"], bool(data_realizada),
        )
        return

    proc = procedures_df[
        procedures_df["nome_procedimento_estudo"].astype(str).str.contains(
            executor_config["procedure_pattern"], regex=True, na=False, flags=re.IGNORECASE
        )
    ]
    if proc.empty:
        logger.warning("%s: no procedure matches %r for executor", label, executor_config["procedure_pattern"])
        return
    procedure_id = int(proc["id"].iloc[0])

    person = polotrial.find_person_by_name(executor_name)
    if not person:
        logger.error("%s: executor %r not found in PoloTrial /pessoas", label, executor_name)
        return
    executor_id = int(person["id"])

    existing = polotrial.list_procedure_executors(procedure_id)
    if any(int(x.get("executor", -1)) == executor_id for x in existing):
        logger.info("%s: executor already linked (procedure=%s)", label, procedure_id)
        return
    if existing:
        # Um segundo executor poderia gerar pagamento em duplicidade
        logger.error(
            "%s: EXECUTOR CONFLICT procedure=%s already has another executor in PoloTrial (ids %s); "
            "REDCap says id=%s. Not changed: check with Finance.",
            label, procedure_id, [x.get("executor") for x in existing], executor_id,
        )
        return

    created = polotrial.create_procedure_executor({
        "co_participante_visita_procedimento": procedure_id,
        "executor": executor_id,
        "data_realizada": data_realizada,
        "data_previsto_pagamento": "",
        "data_realizado_pagamento": "",
        "valor": "",
        "valor_total_procedimento": "",
        "observacoes": "",
    })
    logger.info(
        "%s: executor %s linked to procedure %s (id=%s)",
        label, executor_id, procedure_id, created.get("id"),
    )


def sync_visit_content(
    *,
    polotrial: PoloTrialClient,
    participante_visita_id: int,
    co_protocolo: int,
    redcap_payload: Dict[str, Any],
    procedures_map: List[Dict[str, Any]],
    executor_configs: Iterable[Dict[str, str]],
    label: str,
) -> None:
    """Procedimentos + executores de uma visita já marcada como realizada."""
    procedures_df = load_visit_procedures(
        polotrial=polotrial,
        participante_visita_id=participante_visita_id,
        co_protocolo=co_protocolo,
    )
    sync_procedures(
        procedures_df=procedures_df,
        procedures_map=procedures_map,
        redcap_payload=redcap_payload,
        polotrial=polotrial,
        label=label,
    )
    for executor_config in executor_configs:
        sync_executor(
            procedures_df=procedures_df,
            redcap_payload=redcap_payload,
            executor_config=executor_config,
            polotrial=polotrial,
            label=label,
        )
