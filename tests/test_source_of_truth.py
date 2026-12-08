"""O REDCap é o documento fonte: correções, limpezas, duas visitas no mesmo dia e status."""
import pytest
import requests

from integracao_impact.config import config
from integracao_impact.polotrial_client import PoloTrialClient

from fakes import FakePolotrial, FakeRedcap
from test_flows import REC, V1_PAYLOAD, _with_v1, fast_agenda, run  # noqa: F401

PK = "Concentração sérica de testosterona total e farmacocinética (PK)"
DESC = "Avaliação dos critérios de descontinuação do estudo"
STATUS_FORM = config.PARTICIPANT_STATUS_INSTRUMENT


def v3(procedure, **fields):
    polo = FakePolotrial(procedures=[procedure])
    payload = {"mod_medico_dt_visita": "2027-01-10", "coordenacao_dt_visita": "2027-01-10", **fields}
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): V1_PAYLOAD, (REC, config.V3_EVENT_NAME): payload})
    run(redcap, polo, config.V1_EVENT_NAME)

    def sync(**changes):
        payload.update(changes)
        redcap.data[(REC, config.V3_EVENT_NAME)] = payload
        run(redcap, polo, config.V3_EVENT_NAME)
        return polo.procs_of(polo.visit_by_name(config.V3_POLOTRIAL_EVENT_NAME)["id"])[procedure]

    sync.proc = next(p for p in polo.visit_procs.values()
                     if p["co_participante_visita"] == polo.visit_by_name(config.V3_POLOTRIAL_EVENT_NAME)["id"])
    sync.polo = polo
    return sync


@pytest.mark.parametrize("answers,expected", [
    (["Não"] * 4, None),
    (["Sim", "Não", "Não", "Não"], "2027-01-10"),
    (["Não", "Não", "Não", "Sim"], "2027-01-10"),
    (["Sim", "", "", ""], "2027-01-10"),
    (["Não", "", "Não", "Não"], None),
    (["NA"] * 4, None),
    ([""] * 4, None),
])
def test_discontinuation_needs_at_least_one_yes(answers, expected):
    fields = {f"mod_medico_descontinuacao_{i}": a for i, a in enumerate(answers, 1)}
    assert v3(DESC)(**fields) == expected


def test_procedure_date_already_in_polotrial_is_never_changed(caplog):
    sync = v3(PK, coodenacao_labexames_32="Sim")
    assert sync() == "2027-01-10"
    n = len(sync.polo.calls)
    assert sync(coordenacao_dt_visita="2027-01-12") == "2027-01-10"
    assert "DATE DIFFERS" in caplog.text
    assert [c for c in sync.polo.calls[n:] if c[0] == "update_proc"] == []


def test_manual_date_in_polotrial_is_kept():
    sync = v3(PK, coodenacao_labexames_32="Sim")
    sync.proc["data_executada"] = "2020-01-01"
    assert sync() == "2020-01-01"


@pytest.mark.parametrize("event,instrument,repeat", [
    (config.V3_EVENT_NAME, "status_da_visita", None),
    (config.PK_W3_EVENT_NAME, "status_da_visita", None),
    (config.NP_EVENT_NAME, "modulo_medico", "1"),
])
def test_visit_not_performed_is_not_marked(event, instrument, repeat):
    polo = FakePolotrial(agenda=[config.V1_POLOTRIAL_EVENT_NAME, config.V3_POLOTRIAL_EVENT_NAME,
                                 config.W3_POLOTRIAL_EVENT_NAME])
    payload = {"mod_medico_dt_visita": "2027-01-10", "coordenacao_dt_visita": "2027-01-10", "visita_realizada": "Não"}
    key = (REC, event, repeat) if repeat else (REC, event)
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): V1_PAYLOAD, key: payload})
    run(redcap, polo, config.V1_EVENT_NAME)
    n = len(polo.calls)
    run(redcap, polo, event, instrument, repeat)
    assert len(polo.calls) == n

    payload["visita_realizada"] = "Sim"
    run(redcap, polo, event, instrument, repeat)
    assert len(polo.calls) > n


def test_visit_done_in_polotrial_but_not_performed_in_redcap_alerts(caplog):
    payload = {"mod_medico_dt_visita": "2027-01-10"}
    polo, redcap = _with_v1({(REC, config.V3_EVENT_NAME): payload})
    run(redcap, polo, config.V3_EVENT_NAME)
    payload["visita_realizada"] = "Não"
    run(redcap, polo, config.V3_EVENT_NAME, "status_da_visita")
    assert "PROTOCOL DEVIATION?" in caplog.text and "not performed" in caplog.text


def test_three_week_visit_is_synced():
    polo = FakePolotrial(agenda=[config.V1_POLOTRIAL_EVENT_NAME, config.W3_POLOTRIAL_EVENT_NAME])
    redcap = FakeRedcap({(REC, config.V1_EVENT_NAME): V1_PAYLOAD,
                         (REC, config.PK_W3_EVENT_NAME): {"coordenacao_dt_visita": "2026-12-15"}})
    run(redcap, polo, config.V1_EVENT_NAME)
    assert run(redcap, polo, config.PK_W3_EVENT_NAME, "modulo_de_coordenacao") == "generic"
    assert polo.visit_by_name(config.W3_POLOTRIAL_EVENT_NAME)["data_realizada"] == "2026-12-15"


@pytest.mark.parametrize("answer", ["Não", "NA", ""])
def test_integration_never_clears_a_date(answer, caplog):
    sync = v3(PK, coodenacao_labexames_32="Sim")
    assert sync() == "2027-01-10"
    n = len(sync.polo.calls)
    assert sync(coodenacao_labexames_32=answer) == "2027-01-10"
    assert len(sync.polo.calls) == n and "MANUAL CLEAR NEEDED" in caplog.text


@pytest.mark.parametrize("answer,alert", [("", False), ("Não", True)])
def test_manual_date_is_kept(answer, alert, caplog):
    sync = v3(PK)
    sync.proc["data_executada"] = "2020-01-01"
    assert sync(coodenacao_labexames_32=answer) == "2020-01-01"
    assert ("MANUAL CLEAR NEEDED" in caplog.text) == alert


@pytest.mark.parametrize("event,visit", [
    (config.V1_EVENT_NAME, config.V1_POLOTRIAL_EVENT_NAME), (config.V3_EVENT_NAME, config.V3_POLOTRIAL_EVENT_NAME),
])
def test_erased_visit_date_only_alerts(event, visit, caplog):
    polo, redcap = _with_v1({(REC, config.V3_EVENT_NAME): {"mod_medico_dt_visita": "2027-01-10"}})
    run(redcap, polo, config.V3_EVENT_NAME)
    before, n = polo.visit_by_name(visit)["data_realizada"], len(polo.calls)
    redcap.data[(REC, event)] = {**redcap.data[(REC, event)], "mod_medico_dt_visita": ""}
    run(redcap, polo, event)
    assert "PROTOCOL DEVIATION?" in caplog.text
    assert polo.visit_by_name(visit)["data_realizada"] == before and len(polo.calls) == n


def test_visit_not_filled_yet_does_not_alert(caplog):
    polo, redcap = _with_v1({(REC, config.V3_EVENT_NAME): {"x": "1"}})
    run(redcap, polo, config.V3_EVENT_NAME)
    assert "PROTOCOL DEVIATION?" not in caplog.text


def test_erased_unscheduled_date_alerts_only_its_own_visit(caplog):
    date = {"mod_medico_dt_visita": "2027-02-02"}
    polo, redcap = _with_v1({(REC, config.NP_EVENT_NAME, i): date for i in "12"})
    for i in "12":
        run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", i)
    redcap.data[(REC, config.NP_EVENT_NAME, "2")] = {"x": "1"}
    run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "2")
    assert caplog.text.count("PROTOCOL DEVIATION?") == 1 and len(np_visits(polo)) == 2


def test_erased_randomization_only_alerts(caplog):
    payload = {"mod_medico_dt_visita": "2026-11-28", "randomizacao_dt": "2026-11-28", "randomizacao_3": "200mg"}
    polo, redcap = _with_v1({(REC, config.V2_EVENT_NAME): payload})
    run(redcap, polo, config.V2_EVENT_NAME)
    redcap.data[(REC, config.V2_EVENT_NAME)] = {**payload, "randomizacao_dt": ""}
    run(redcap, polo, config.V2_EVENT_NAME)
    part = next(iter(polo.participants.values()))
    assert part["data_randomizacao"] == "2026-11-28" and "PROTOCOL DEVIATION?" in caplog.text


def test_inclusion_date_follows_v1_date():
    polo, redcap = _with_v1({})
    redcap.data[(REC, config.V1_EVENT_NAME)] = {**V1_PAYLOAD, "mod_medico_dt_visita": "2026-11-25"}
    run(redcap, polo, config.V1_EVENT_NAME)
    part = next(iter(polo.participants.values()))
    assert part["data_inclusao"] == "2026-11-25"
    assert polo.find_volunteer_by_name(REC)["data_inclusao"] == "2026-11-25"
    assert polo.visit_by_name(config.V1_POLOTRIAL_EVENT_NAME)["data_realizada"] == "2026-11-25"
    n = len(polo.calls)
    run(redcap, polo, config.V1_EVENT_NAME)
    assert len(polo.calls) == n


def test_inclusion_date_comes_from_demographics():
    polo = FakePolotrial()
    payload = {**V1_PAYLOAD, "dados_pessoais_0": "2026-11-19"}
    run(FakeRedcap({(REC, config.V1_EVENT_NAME): payload}), polo, config.V1_EVENT_NAME, "demografia")
    part = next(iter(polo.participants.values()))
    assert part["data_inclusao"] == "2026-11-19"
    assert polo.find_volunteer_by_name(REC)["data_inclusao"] == "2026-11-19"
    assert polo.visit_by_name(config.V1_POLOTRIAL_EVENT_NAME)["data_realizada"] == "2026-11-21"


def test_demographics_alone_creates_participant_without_marking_v1():
    polo = FakePolotrial()
    payload = {k: v for k, v in V1_PAYLOAD.items() if not k.startswith("mod_medico")}
    payload["dados_pessoais_0"] = "2026-11-19"
    run(FakeRedcap({(REC, config.V1_EVENT_NAME): payload}), polo, config.V1_EVENT_NAME, "demografia")
    assert len(polo.participants) == 1
    assert polo.visit_by_name(config.V1_POLOTRIAL_EVENT_NAME)["data_realizada"] is None


def test_second_executor_is_never_added(caplog):
    polo, redcap = _with_v1({})
    polo.people["Dra. Beltrana"] = 88
    redcap.data[(REC, config.V1_EVENT_NAME)] = {**V1_PAYLOAD, "consentimento_q18": "Dra. Beltrana"}
    run(redcap, polo, config.V1_EVENT_NAME)
    assert [x["executor"] for x in polo.executors] == [77] and "EXECUTOR CONFLICT" in caplog.text


@pytest.mark.parametrize("names,expected", [(["Ana Silva Souza", "Ana Silva"], 1), (["Ana Silva Souza"], None)])
def test_executor_search_requires_identical_name(monkeypatch, names, expected):
    client = PoloTrialClient("https://polo.test/api", "u", "p")
    response = requests.Response()
    response.status_code = 200
    monkeypatch.setattr(response, "json", lambda: [{"id": i, "ds_nome": n} for i, n in enumerate(names)])
    monkeypatch.setattr(client, "_requests", lambda *a, **k: response)
    assert (client.find_person_by_name("Ana Silva") or {}).get("id") == expected


def np_visits(polo, name=config.VNP_POLOTRIAL_EVENT_NAME):
    return [v for v in polo.visits.values() if v["nome_tarefa"] == name]


def test_two_unscheduled_visits_on_the_same_day():
    date = {"mod_medico_dt_visita": "2027-02-02"}
    polo, redcap = _with_v1({(REC, config.NP_EVENT_NAME, i): date for i in "12"})
    for i in "1212":
        run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", i)
    assert [v["data_realizada"] for v in np_visits(polo)] == ["2027-02-02"] * 2


def test_v3_and_unscheduled_visit_on_the_same_day():
    date = {"mod_medico_dt_visita": "2027-02-02"}
    polo, redcap = _with_v1({(REC, config.V3_EVENT_NAME): date, (REC, config.NP_EVENT_NAME, "1"): date})
    run(redcap, polo, config.V3_EVENT_NAME, "modulo_medico")
    run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "1")
    assert polo.visit_by_name("V3")["data_realizada"] == "2027-02-02"
    assert len(np_visits(polo)) == 1


def test_changing_unscheduled_date_updates_the_same_visit():
    polo, redcap = _with_v1({(REC, config.NP_EVENT_NAME, "1"): {"mod_medico_dt_visita": "2027-02-02"}})
    run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "1")
    redcap.data[(REC, config.NP_EVENT_NAME, "1")] = {"mod_medico_dt_visita": "2027-02-05"}
    run(redcap, polo, config.NP_EVENT_NAME, "modulo_medico", "1")
    assert [v["data_realizada"] for v in np_visits(polo)] == ["2027-02-05"]


def test_status_follows_redcap_in_any_event():
    polo, redcap = _with_v1({})
    part = next(iter(polo.participants.values()))
    for label, code in (("Ativo", "11"), ("Descontinuado", "309"), ("Ativo", "11")):
        redcap.data[(REC, "evento_status_arm_1")] = {config.PARTICIPANT_STATUS: label}
        assert run(redcap, polo, "evento_status_arm_1", STATUS_FORM) == "status"
        assert part["status_participante"] == code
    n = len(polo.calls)
    run(redcap, polo, "evento_status_arm_1", STATUS_FORM)
    assert len(polo.calls) == n


def test_corrected_demographics_update_the_volunteer():
    polo, redcap = _with_v1({})
    redcap.data[(REC, config.V1_EVENT_NAME)] = {**V1_PAYLOAD, "dados_pessoais_4": "1981-06-11"}
    run(redcap, polo, config.V1_EVENT_NAME, "demografia")
    vol = polo.find_volunteer_by_name(REC)
    assert vol["data_nascimento"] == "1981-06-11" and len(polo.volunteers) == 1


@pytest.mark.parametrize("names,expected", [
    (["102-10", "102-1"], 1), (["102-10"], None), ([" 102-1 "], 0), ([], None),
])
def test_volunteer_search_requires_identical_name(monkeypatch, names, expected):
    client = PoloTrialClient("https://polo.test/api", "u", "p")
    response = requests.Response()
    response.status_code = 200
    monkeypatch.setattr(response, "json", lambda: [{"id": i, "nome": n} for i, n in enumerate(names)])
    monkeypatch.setattr(client, "_requests", lambda *a, **k: response)
    found = client.find_volunteer_by_name("102-1")
    assert (found or {}).get("id") == expected
