"""
Sincronização manual (reprocessar um registro sem esperar o DET).

    uv run python -m integracao_impact.cli --record-id 1 --event visita_1_arm_1
    uv run python -m integracao_impact.cli --record-id 1 --event eventos_nao_progra_arm_1 \
        --instrument modulo_medico --repeat-instance 2
"""
from __future__ import annotations

import argparse
import logging

from dotenv import load_dotenv

from integracao_impact.config import Settings
from integracao_impact.dispatch import dispatch_event
from integracao_impact.logging_conf import log_context, new_det_id, setup_logging
from integracao_impact.polotrial_client import PoloTrialClient
from integracao_impact.redcap_client import RedcapClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync one REDCap record/event to PoloTrial")
    parser.add_argument("--record-id", required=True)
    parser.add_argument("--event", required=True, help="REDCap unique event name")
    parser.add_argument("--instrument", default="", help="Required for eventos_nao_progra_arm_1")
    parser.add_argument("--repeat-instance", default=None)
    parser.add_argument("--debug", action="store_true", help="Detailed log (LOG_LEVEL=DEBUG)")
    args = parser.parse_args()

    load_dotenv(override=True)
    setup_logging(level="DEBUG" if args.debug else None)
    settings = Settings.from_env()
    with log_context(det_id=f"cli-{new_det_id()}", record_id=args.record_id, event_name=args.event):
        try:
            handler = dispatch_event(
                record_id=args.record_id,
                event_name=args.event,
                instrument=args.instrument,
                repeat_instance=args.repeat_instance,
                redcap=RedcapClient(settings.redcap_api_url, settings.redcap_api_key),
                polotrial=PoloTrialClient(
                    settings.polotrial_api_url, settings.polotrial_username, settings.polotrial_password
                ),
                protocol_nickname=settings.protocol_nickname,
            )
        except Exception:
            logging.getLogger(__name__).exception("CLI SYNC FAILED")
            raise SystemExit(1)
    print(f"handler: {handler}")


if __name__ == "__main__":
    main()
