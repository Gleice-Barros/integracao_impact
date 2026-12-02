"""Clientes falsos em memória para testar os fluxos sem acessar REDCap/PoloTrial."""
from __future__ import annotations

import itertools
from typing import Any, Dict, List, Optional

from integracao_impact.config import config


class FakeRedcap:
    def __init__(self, data: Dict[tuple, Dict[str, Any]] | None = None):
        # chave: (record_id, event_name) ou (record_id, event_name, repeat_instance)
        self.data = data or {}

    def export_record_eav(self, record_id, event_name, *, repeat_instance=None, **_):
        if repeat_instance is not None:
            return dict(self.data.get((record_id, event_name, str(repeat_instance)), {}))
        return dict(self.data.get((record_id, event_name), {}))


DEFAULT_PROCEDURES = [
    "Termo de Consentimento Livre e Esclarecido (TCLE)",
    "Sinais vitais",
    "Consulta Médica",
    "Reembolso",
]


class FakePolotrial:
    """Simula a API: agenda gerada ao criar participante, procedimentos por visita."""

    def __init__(self, agenda: List[str] | None = None, procedures: List[str] | None = None):
        self._ids = itertools.count(1000)
        self.agenda = agenda or [
            config.V1_POLOTRIAL_EVENT_NAME, config.V2_POLOTRIAL_EVENT_NAME,
            config.V3_POLOTRIAL_EVENT_NAME, config.W1_POLOTRIAL_EVENT_NAME,
        ]
        self.procedure_names = procedures or DEFAULT_PROCEDURES
        self.volunteers: Dict[int, Dict] = {}
        self.participants: Dict[int, Dict] = {}
        self.visits: Dict[int, Dict] = {}
        self.visit_procs: Dict[int, Dict] = {}
        self.executors: List[Dict] = []
        self.people = {"Dr. Fulano": 77}
        self.arms = [{"id": 5, "nome": config.SCREENING_ARM_NAME}]
        self.calls: List[tuple] = []

    # voluntários
    def find_volunteer_by_name(self, name):
        return next((v for v in self.volunteers.values() if v["nome"] == name), None)

    def create_volunteer(self, payload):
        vid = next(self._ids)
        self.volunteers[vid] = {"id": vid, **payload}
        self.calls.append(("create_volunteer", payload))
        return self.volunteers[vid]

    def update_volunteer(self, vid, payload):
        self.volunteers[vid].update(payload)
        self.calls.append(("update_volunteer", payload))
        return self.volunteers[vid]

    # protocolo / braços
    def get_protocol(self, *, co_centro, apelido_protocolo):
        return {"id": 42} if co_centro == config.POLOTRIAL_SITE_CODE else None

    def list_arms(self, co_protocolo):
        return list(self.arms)

    # participantes
    def find_participant(self, *, co_voluntario, co_protocolo):
        return next(
            (p for p in self.participants.values()
             if p["co_voluntario"] == co_voluntario and p["co_protocolo"] == co_protocolo),
            None,
        )

    def get_participant(self, pid):
        return dict(self.participants[pid])

    def create_participant(self, payload):
        pid = next(self._ids)
        self.participants[pid] = {"id": pid, **payload}
        self.calls.append(("create_participant", payload))
        for name in self.agenda:
            self._add_visit(pid, name)
        return self.participants[pid]

    def update_participant(self, pid, payload):
        self.participants[pid].update(payload)
        self.calls.append(("update_participant", pid, payload))
        return self.participants[pid]

    # visitas
    def _add_visit(self, pid, name, **extra):
        vid = next(self._ids)
        self.visits[vid] = {"id": vid, "co_participante": pid, "nome_tarefa": name,
                            "data_realizada": None, "status": 10, "co_tarefa": 9, **extra}
        for proc in self.procedure_names:
            self._add_proc(vid, proc)
        return self.visits[vid]

    def _add_proc(self, vid, name):
        pid = next(self._ids)
        self.visit_procs[pid] = {"id": pid, "co_participante_visita": vid, "data_executada": None,
                                 "co_protocolo_procedimento": 1,
                                 "dados_protocolo_procedimento": {"nome_procedimento_estudo": name}}

    def list_participant_visits(self, *, co_participante):
        return [dict(v) for v in self.visits.values() if v["co_participante"] == co_participante]

    def get_participant_visit(self, vid):
        return dict(self.visits[vid])

    def update_participant_visit(self, vid, payload):
        self.visits[vid].update(payload)
        self.calls.append(("update_visit", vid, payload))
        return self.visits[vid]

    def create_participant_visit(self, payload):
        vid = next(self._ids)
        self.visits[vid] = {"id": vid, **payload}  # sem procedimentos, como a API real
        self.calls.append(("create_visit", payload))
        return self.visits[vid]

    # procedimentos
    def list_participant_visit_procedures(self, *, co_participante_visita):
        return [dict(p) for p in self.visit_procs.values() if p["co_participante_visita"] == co_participante_visita]

    def list_protocol_procedures(self, *, co_protocolo):
        return [{"id": i, "nome_procedimento_estudo": n} for i, n in enumerate(self.procedure_names)]

    def update_participant_visit_procedure(self, proc_id, payload):
        self.visit_procs[proc_id].update(payload)
        self.calls.append(("update_proc", proc_id, payload))
        return self.visit_procs[proc_id]

    def create_participant_visit_procedure(self, payload):
        vid = payload["co_participante_visita"]
        self._add_proc(vid, self.procedure_names[0])
        return {"id": 1}

    # executores
    def find_person_by_name(self, name):
        return {"id": self.people[name]} if name in self.people else None

    def list_procedure_executors(self, proc_id):
        return [e for e in self.executors if e["co_participante_visita_procedimento"] == proc_id]

    def create_procedure_executor(self, payload):
        self.executors.append(payload)
        return {"id": len(self.executors)}

    # helpers de teste
    def visit_by_name(self, name):
        return next(v for v in self.visits.values() if v["nome_tarefa"] == name)

    def procs_of(self, vid):
        return {p["dados_protocolo_procedimento"]["nome_procedimento_estudo"]: p["data_executada"]
                for p in self.visit_procs.values() if p["co_participante_visita"] == vid}
