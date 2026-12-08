import logging

import pandas as pd
import pytest
import requests

from integracao_impact.logging_conf import log_context, setup_logging
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.sync_engine import sync_procedures

from fakes import FakePolotrial

RULE = {"procedure_name": "PK", "redcap_positive_value": "Sim", "redcap_check_field": "chk", "redcap_date_field": "dt"}


@pytest.fixture
def restore_logging():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    root.handlers[:] = []  # setup_logging usa force=True, que fecharia os handlers do pytest
    yield
    for h in root.handlers:
        h.close()
    root.handlers[:] = handlers
    root.setLevel(level)


def test_files_have_det_context_and_errors_are_separated(tmp_path, restore_logging):
    setup_logging(str(tmp_path / "sync.log"), level="DEBUG")
    log = logging.getLogger("t")
    with log_context(det_id="abc", record_id="IMP\n1", event_name="ev"):
        log.debug("detalhe")
        log.warning("problema")
    log.warning("fora")
    full = (tmp_path / "sync.log").read_text("utf-8")
    errors = (tmp_path / "sync.errors.log").read_text("utf-8")
    assert "[det=abc rec=IMP?1 ev=ev]" in full and "detalhe" in full
    assert "problema" in errors and "detalhe" not in errors
    assert len(full.splitlines()) == 3 and "[-]" in full.splitlines()[-1]


def _sync(payload):
    polo = FakePolotrial()
    polo.visit_procs[1] = {"id": 1, "co_participante_visita": 1}
    df = pd.DataFrame([{"id": 1, "nome_procedimento_estudo": "PK", "data_executada": None}])
    return sync_procedures(
        procedures_df=df, procedures_map=[RULE], redcap_payload=payload, polotrial=polo, label="V2"
    )


@pytest.mark.parametrize("payload,expected,level", [
    ({"dt": "2026-12-01"}, "check field ['chk'] is empty", logging.DEBUG),
    ({}, "check field ['chk'] is empty", logging.DEBUG),
    ({"chk": "Não coletado"}, "not as done", logging.DEBUG),
    ({"chk": "Sim"}, "but check field ['chk'] is filled", logging.WARNING),
])
def test_reason_why_procedure_was_not_sent(caplog, payload, expected, level):
    caplog.set_level(logging.DEBUG)
    assert _sync(payload) == 0
    assert any(expected in r.getMessage() and r.levelno == level for r in caplog.records)
    assert "not_sent=1" in caplog.text


@pytest.mark.parametrize("answer,sent", [("Não", 0), ("Não coletado", 0), ("NA", 0), ("Outro", 0), ("Sim", 1)])
def test_negative_answer_never_sends_date(caplog, answer, sent):
    caplog.set_level(logging.DEBUG)
    assert _sync({"chk": answer, "dt": "2026-12-01"}) == sent
    assert ("not as done" in caplog.text) == (sent == 0)


@pytest.mark.parametrize("status,level", [(200, logging.DEBUG), (404, logging.ERROR)])
def test_http_log_has_field_names_but_no_values(caplog, monkeypatch, status, level):
    caplog.set_level(logging.DEBUG)
    client = PoloTrialClient("https://polo.test/api", "u", "p")
    client._authed = True
    response = requests.Response()
    response.status_code = status
    monkeypatch.setattr(client.session, "request", lambda *a, **k: response)
    client._requests("PUT", "/voluntarios/1", json={"iniciais": "SEGREDO"})
    rec = next(r for r in caplog.records if "/voluntarios/1" in r.getMessage())
    assert rec.levelno == level and "iniciais" in rec.getMessage()
    assert "SEGREDO" not in caplog.text


@pytest.mark.parametrize("second_status,error_logged", [(200, False), (401, True)])
def test_expired_session_is_not_an_error_unless_login_fails(caplog, monkeypatch, second_status, error_logged):
    caplog.set_level(logging.DEBUG)
    client = PoloTrialClient("https://polo.test/api", "u", "p")
    client._authed = True
    logins = []
    monkeypatch.setattr(client, "_login", lambda: logins.append(1))
    statuses = iter([401, second_status])

    def fake_request(*a, **k):
        response = requests.Response()
        response.status_code = next(statuses)
        return response

    monkeypatch.setattr(client.session, "request", fake_request)
    assert client._requests("GET", "/voluntarios", params={"nome": "x"}).status_code == second_status
    assert logins == [1]
    assert any(r.levelno >= logging.ERROR for r in caplog.records) == error_logged
    assert "session expired" in caplog.text
