"""
Webhook FastAPI que recebe o Data Entry Trigger (DET) do REDCap.

URL a configurar no REDCap (Project Setup > Additional customizations > Data Entry Trigger):
    https://<subdominio>/redcap-impact-det   (com WEBHOOK_TOKEN: acrescente ?token=<WEBHOOK_TOKEN>)
"""
from __future__ import annotations

import hmac
import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Form, Query, Response, status

from integracao_impact import __version__
from integracao_impact.config import Settings
from integracao_impact.dispatch import dispatch_event
from integracao_impact.logging_conf import log_context, new_det_id, setup_logging
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient

logger = logging.getLogger(__name__)

_settings: Settings | None = None
_redcap: RedcapClient | None = None
_polotrial: PoloTrialClient | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _settings, _redcap, _polotrial
    load_dotenv(override=True)
    setup_logging()
    _settings = Settings.from_env()
    _redcap = RedcapClient(_settings.redcap_api_url, _settings.redcap_api_key)
    _polotrial = PoloTrialClient(
        _settings.polotrial_api_url, _settings.polotrial_username, _settings.polotrial_password
    )
    if not _settings.webhook_token:
        logger.warning("WEBHOOK_TOKEN not set: the DET endpoint must be restricted by the server firewall (port 443 for REDCap only)")
    logger.info("Webhook started for protocol %s", _settings.protocol_nickname)
    yield
    logger.info("Webhook stopped")


app = FastAPI(
    title="IMPACT - T integration - REDCap DET -> PoloTrial",
    version=__version__,
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {"status": "ok", "version": __version__}


@app.post("/redcap-impact-det")
async def redcap_impact_det(
    background_tasks: BackgroundTasks,
    token: str = Query(default=""),
    project_id: str = Form(...),
    record: str = Form(...),
    redcap_event_name: str = Form(default=""),
    instrument: str = Form(default=""),
    redcap_repeat_instance: Optional[str] = Form(default=None),
    redcap_repeat_instrument: Optional[str] = Form(default=None),
    username: str = Form(default=""),
):
    assert _settings is not None

    if _settings.webhook_token and not hmac.compare_digest(token, _settings.webhook_token):
        logger.warning("DET rejected: invalid token (project_id=%s)", project_id)
        return Response(status_code=status.HTTP_403_FORBIDDEN)

    if _settings.redcap_project_id and project_id.strip() != _settings.redcap_project_id:
        logger.warning("DET rejected: unexpected project_id=%s", project_id)
        return Response(status_code=status.HTTP_403_FORBIDDEN)

    if not redcap_event_name or not record:
        return Response(
            status_code=status.HTTP_400_BAD_REQUEST,
            content="redcap_event_name and record are required",
        )

    det_id = new_det_id()
    logger.info(
        "DET received: det=%s record=%r event=%r instrument=%r repeat=%r/%r user=%r",
        det_id, record, redcap_event_name, instrument, redcap_repeat_instrument, redcap_repeat_instance, username,
    )
    background_tasks.add_task(
        _run_sync,
        record_id=record,
        event_name=redcap_event_name,
        instrument=instrument,
        repeat_instance=redcap_repeat_instance,
        det_id=det_id,
    )
    return {"status": "accepted"}


def _run_sync(
    *, record_id: str, event_name: str, instrument: str, repeat_instance: str | None, det_id: str
) -> None:
    with log_context(det_id=det_id, record_id=record_id, event_name=event_name):
        _run_sync_logged(
            record_id=record_id, event_name=event_name, instrument=instrument, repeat_instance=repeat_instance
        )


def _run_sync_logged(*, record_id: str, event_name: str, instrument: str, repeat_instance: str | None) -> None:
    """Executa em thread separada; erros são apenas registrados (o REDCap não reenvia DETs)."""
    assert _redcap is not None and _polotrial is not None and _settings is not None
    started = time.monotonic()
    try:
        handler = dispatch_event(
            record_id=record_id,
            event_name=event_name,
            instrument=instrument,
            repeat_instance=repeat_instance,
            redcap=_redcap,
            polotrial=_polotrial,
            protocol_nickname=_settings.protocol_nickname,
        )
        logger.info("DET done: handler=%s in %.1fs", handler, time.monotonic() - started)
    except Exception:
        logger.exception(
            "DET FAILED after %.1fs: record=%r event=%r instrument=%r repeat=%r",
            time.monotonic() - started, record_id, event_name, instrument, repeat_instance,
        )
