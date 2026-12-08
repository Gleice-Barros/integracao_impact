"""
Centros: REDCap -> co_centro PoloTrial.

Chave: número do DAG do REDCap, que é o prefixo do record_id ("367" em "367-5").
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

SITE_CODE_MAPPING = {
    "367": "102",  # Maia Serviços Médicos LTDA
}


def site_code_for(record_id: str) -> str:
    """co_centro PoloTrial do participante, pelo prefixo (DAG) do record_id."""
    dag = str(record_id).split("-", 1)[0].strip() if "-" in str(record_id) else ""
    code = SITE_CODE_MAPPING.get(dag)
    if not code:
        logger.error("SITE NOT MAPPED: record %s (DAG %r) has no site in mappings/site_maps.py", record_id, dag)
        raise RuntimeError(f"Site not mapped for record {record_id!r} (DAG {dag!r})")
    return code
