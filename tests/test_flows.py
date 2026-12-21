import pytest

from integracao_impact.config import config
from integracao_impact.dispatch import dispatch_event

from fakes import FakePolotrial, FakeRedcap

REC = "IMP-001"

V1_PAYLOAD = {
    "dados_pessoais_1_1": "A.B.C.",
    "dados_pessoais_4": "1980-05-10",
    "dados_pessoais_5": "Masculino",
    "dados_pessoais_9": "Morena ou parda",
    "consentimento_2": "Consentimento",
    "consentimento_9": "2026-11-20",
    "consentimento_q18": "Dr. Fulano",
    "mod_medico_dt_visita": "2026-11-21",
    "mod_medico_sin_vitais_1": "Sim",
    "mod_medico_sin_vitais_dth": "2026-11-21 09:30",
}


@pytest.fixture(autouse=True)
def fast_agenda(monkeypatch):
    monkeypatch.setattr(config, "AGENDA_WAIT_INTERVAL_S", 0)


def run(redcap, polo, event, instrument="", repeat=None):
    return dispatch_event(
        record_id=REC, event_name=event, instrument=instrument, repeat_instance=repeat,
        redcap=redcap, polotrial=polo, protocol_nickname="IMPACT - T",
    )


def test_v1_creates_volunteer_participant_and_fills_visit():
    polo = FakePolotrial()
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): V1_PAYLOAD})

    assert run(redcap, polo, config.V1_EVENT_NAME, "demografia") == "v1_screening"

    vol = polo.find_volunteer_by_name(REC)
    assert vol["sexo"] == "603" and "raca_cor" not in vol
    assert vol["data_inclusao"] == "2026-11-21"  # data da V1, não do TCLE
    part = next(iter(polo.participants.values()))
    assert part["co_braco"] == 5 and part["status_participante"] == "540"

    v1 = polo.visit_by_name(config.V1_POLOTRIAL_EVENT_NAME)
    assert v1["data_realizada"] == "2026-11-21" and v1["status"] == 20
    procs = polo.procs_of(v1["id"])
    assert procs["Termo de Consentimento Livre e Esclarecido (TCLE)"] == "2026-11-20"
    assert procs["Sinais vitais"] == "2026-11-21"
    assert procs["Consulta Médica"] == "2026-11-21"
    assert procs["Reembolso"] is None
    assert polo.executors and polo.executors[0]["executor"] == 77


def test_v1_is_idempotent():
    polo = FakePolotrial()
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): V1_PAYLOAD})
    run(redcap, polo, config.V1_EVENT_NAME)
    n_calls = len(polo.calls)
    run(redcap, polo, config.V1_EVENT_NAME)

    assert len(polo.volunteers) == 1 and len(polo.participants) == 1
    assert len(polo.executors) == 1
    assert len(polo.calls) == n_calls  # segunda execução não escreve nada


def test_v1_without_consent_or_visit_date_does_nothing():
    polo = FakePolotrial()
    run(FakeRedcap({(REC, config.V1_EVENT_NAME): {"dados_pessoais_1_1": "A.B."}}), polo, config.V1_EVENT_NAME)
    assert not polo.volunteers


def _with_v1(extra):
    data = {(REC, config.V1_EVENT_NAME): V1_PAYLOAD}
    data.update(extra)
    polo, redcap = FakePolotrial(), FakeRedcap(data)
    run(redcap, polo, config.V1_EVENT_NAME)
    return polo, redcap


def test_generic_visit_pk_uses_coordenacao_date():
    polo, redcap = _with_v1({(REC, config.PK_W1_EVENT_NAME): {"coordenacao_dt_visita": "2026-12-01"}})
    assert run(redcap, polo, config.PK_W1_EVENT_NAME, "modulo_de_coordenacao") == "generic"
    assert polo.visit_by_name(config.W1_POLOTRIAL_EVENT_NAME)["data_realizada"] == "2026-12-01"


def test_v1_links_tcle_and_medical_consultation_executors_once():
    polo = FakePolotrial()
    polo.people["Dra. Beltrana"] = 88
    payload = {**V1_PAYLOAD, "mod_medico_executor": "Dra. Beltrana", "mod_medico_dt_cm": "2026-11-21"}
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): payload})
    run(redcap, polo, config.V1_EVENT_NAME)
    run(redcap, polo, config.V1_EVENT_NAME)

    linked = {
        polo.visit_procs[e["co_participante_visita_procedimento"]]["dados_protocolo_procedimento"][
            "nome_procedimento_estudo"]: (e["executor"], e["data_realizada"])
        for e in polo.executors
    }
    assert len(polo.executors) == 2
    assert linked["Consulta Médica"] == (88, "2026-11-21")
    assert linked["Termo de Consentimento Livre e Esclarecido (TCLE)"] == (77, "2026-11-20")


@pytest.mark.parametrize("event,instrument,repeat", [
    (config.V2_EVENT_NAME, "modulo_medico", None),
    (config.V3_EVENT_NAME, "modulo_medico", None),
    (config.NP_EVENT_NAME, "modulo_medico", "1"),
])
def test_medical_consultation_executor_in_other_visits(event, instrument, repeat):
    key = (REC, event, repeat) if repeat else (REC, event)
    polo, redcap = _with_v1({key: {
        "mod_medico_dt_visita": "2027-01-10", "mod_medico_executor": "Dr. Fulano", "mod_medico_dt_cm": "2027-01-10",
    }})
    # visita NP nova: o fake liga só um procedimento por cópia; garante a Consulta Médica
    polo.procedure_names = ["Consulta Médica"]
    run(redcap, polo, event, instrument, repeat)
    assert [e["data_realizada"] for e in polo.executors if e["data_realizada"].startswith("2027")] == ["2027-01-10"]


@pytest.mark.parametrize("field", ["dados_pessoais_1_1", "dados_pessoais_4", "dados_pessoais_5"])
def test_v1_waits_for_demographics(field):
    polo = FakePolotrial()
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): {**V1_PAYLOAD, field: ""}})
    run(redcap, polo, config.V1_EVENT_NAME, "modulo_medico")
    assert not polo.calls

    redcap.data[(REC, config.V1_EVENT_NAME)] = V1_PAYLOAD
    run(redcap, polo, config.V1_EVENT_NAME, "demografia")
    assert len(polo.volunteers) == 1 and len(polo.participants) == 1


@pytest.mark.parametrize("event,field,date_field", [
    (config.V1_EVENT_NAME, "coodenacao_labexames_1a", "coodenacao_labexames_dt_11"),
    (config.V2_EVENT_NAME, "coodenacao_labexames_1b", "coodenacao_labexames_1a_60"),
    (config.V3_EVENT_NAME, "coodenacao_labexames_1b", "coodenacao_labexames_1a_60"),
])
@pytest.mark.parametrize("answer,expected", [("Coletado", "2026-12-05"), ("Não coletado", None)])
def test_testosterone_is_read_in_every_visit(event, field, date_field, answer, expected):
    name = "Testosterona Total - LC-MS/MS"
    polo = FakePolotrial(procedures=[name])
    lab = {field: answer, date_field: "2026-12-05", "mod_medico_dt_visita": "2026-12-05"}
    data = {(REC, config.V1_EVENT_NAME): V1_PAYLOAD}
    data[(REC, event)] = {**data.get((REC, event), {}), **lab}
    redcap = FakeRedcap(data)
    run(redcap, polo, config.V1_EVENT_NAME)
    visit_names = {config.V1_EVENT_NAME: config.V1_POLOTRIAL_EVENT_NAME,
                   config.V2_EVENT_NAME: config.V2_POLOTRIAL_EVENT_NAME,
                   config.V3_EVENT_NAME: config.V3_POLOTRIAL_EVENT_NAME}
    run(redcap, polo, event)
    assert polo.procs_of(polo.visit_by_name(visit_names[event])["id"])[name] == expected


def test_cli_show_payload_prints_body_without_calling_polotrial(monkeypatch, capsys):
    from integracao_impact import cli

    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): {**V1_PAYLOAD, "dados_pessoais_0": "2026-11-19"}})
    monkeypatch.setattr(cli, "RedcapClient", lambda *a, **k: redcap)
    monkeypatch.setattr(cli, "PoloTrialClient", lambda *a, **k: pytest.fail("PoloTrial must not be called"))
    monkeypatch.setattr(cli, "load_dotenv", lambda **_: None)
    monkeypatch.setattr(cli, "setup_logging", lambda **_: None)
    for k, v in {"REDCAP_API_URL": "r", "REDCAP_API_KEY": "k", "POLOTRIAL_API_URL": "https://polo.test/api/",
                 "POLOTRIAL_API_USERNAME": "u", "POLOTRIAL_API_PASSWORD": "p"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr("sys.argv", ["cli", "--record-id", REC, "--show-payload"])
    cli.main()
    out = capsys.readouterr().out
    assert "POST https://polo.test/api/voluntarios" in out
    assert '"data_inclusao": "2026-11-19"' in out and '"nome": "IMP-001"' in out


def test_generic_visit_before_v1_fails_clearly():
    polo = FakePolotrial()
    redcap = FakeRedcap({(REC, config.V3_EVENT_NAME): {"mod_medico_dt_visita": "2027-01-10"}})
    with pytest.raises(RuntimeError, match="Was V1 synced"):
        run(redcap, polo, config.V3_EVENT_NAME)


def test_v2_sets_randomization_date():
    polo, redcap = _with_v1({(REC, config.V2_EVENT_NAME): {
        "mod_medico_dt_visita": "2026-11-28", "randomizacao_dt": "2026-11-28", "randomizacao_3": "200mg",
    }})
    assert run(redcap, polo, config.V2_EVENT_NAME, "mdulo_de_randomizao") == "v2_randomization"
    part = next(iter(polo.participants.values()))
    assert part["data_randomizacao"] == "2026-11-28" and part["co_braco"] == 5
    assert polo.visit_by_name(config.V2_POLOTRIAL_EVENT_NAME)["status"] == 20


def test_vnp_creates_new_visit_and_links_procedures_then_reuses_it():
    polo, redcap = _with_v1({(REC, config.NP_EVENT_NAME, "1"): {"mod_medico_dt_visita": "2027-02-02"}})
    assert run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "1") == "repeatable"
    vnps = [v for v in polo.visits.values() if v["nome_tarefa"] == config.VNP_POLOTRIAL_EVENT_NAME]
    assert len(vnps) == 1 and vnps[0]["data_realizada"] == "2027-02-02"
    assert polo.list_participant_visit_procedures(co_participante_visita=vnps[0]["id"])

    run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "1")
    assert len([v for v in polo.visits.values() if v["nome_tarefa"] == config.VNP_POLOTRIAL_EVENT_NAME]) == 1


def test_ct_requires_contact_done():
    polo, redcap = _with_v1({(REC, config.CT_EVENT_NAME, "1"): {"mod_ct_dt_visita": "2027-03-03", "mod_ct_rev_1": "Não"}})
    run(redcap, polo, config.CT_EVENT_NAME, "modulo_consulta_telefonica", "1")
    assert not [v for v in polo.visits.values() if v["nome_tarefa"] == config.CT_POLOTRIAL_EVENT_NAME]

    redcap.data[(REC, config.CT_EVENT_NAME, "1")]["mod_ct_rev_1"] = "Sim"
    run(redcap, polo, config.CT_EVENT_NAME, "modulo_consulta_telefonica", "1")
    ct = [v for v in polo.visits.values() if v["nome_tarefa"] == config.CT_POLOTRIAL_EVENT_NAME]
    assert len(ct) == 1 and ct[0]["data_realizada"] == "2027-03-03"


@pytest.mark.parametrize("event,instrument", [
    ("pk_t0_arm_1", ""),
    ("pk_12_semanas_arm_1", ""),
    (config.NP_EVENT_NAME, "modulo_eventos_adversos"),
    (config.NP_EVENT_NAME, "modulo_medicacao_concomitante"),
    ("evento_inexistente_arm_1", ""),
])
def test_events_without_visit_are_ignored(event, instrument):
    polo = FakePolotrial()
    assert run(FakeRedcap(), polo, event, instrument) == "ignored"
    assert not polo.calls
