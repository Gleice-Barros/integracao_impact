from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple


def normalize(text: str) -> str:
    """Lowercase, sem acentos e com espaços colapsados (para comparar nomes)."""
    nfkd = unicodedata.normalize("NFKD", str(text))
    ascii_only = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(ascii_only.lower().split())


def map_value(mapping: Mapping[str, str], value: Any) -> Optional[str]:
    """Busca `value` no mapeamento: exato primeiro, depois ignorando caixa/acentos."""
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw in mapping:
        return mapping[raw]
    key = normalize(raw)
    for k, v in mapping.items():
        if normalize(k) == key:
            return v
    return None


def first_filled(payload: Dict[str, Any], fields: Iterable[str]) -> str:
    """Retorna o primeiro valor não vazio entre `fields` (ou "")."""
    for field in fields:
        value = str(payload.get(field) or "").strip()
        if value:
            return value
    return ""


def to_iso_date(value: Any) -> Optional[str]:
    """Extrai YYYY-MM-DD de 'YYYY-MM-DD' ou 'YYYY-MM-DD HH:MM[:SS]'. None se inválido."""
    match = re.match(r"(\d{4}-\d{2}-\d{2})", str(value or "").strip())
    if not match:
        return None
    try:
        datetime.strptime(match.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return match.group(1)


NOT_ANSWERED = {"na", "n/a", "n.a.", "nd", "ni", "nsa", "unk", "desconhecido"}


def is_negative(value: Any) -> bool:
    """True para "Não", "Não coletado", "NA" e equivalentes."""
    text = normalize(value or "")
    return text in NOT_ANSWERED or text.split(" ")[0] == "nao"


def evaluate_rule(rule: Mapping[str, Any], payload: Mapping[str, Any]) -> Tuple[str, Optional[str], str]:
    """Avalia uma regra de procedures_maps contra o REDCap. Retorna (resultado, data ISO, motivo).

    send     realizado: enviar a data
    no       respondido e não realizado ("Não", "NA"...)
    blank    sem resposta ou sem data
    missing  respondido como realizado, mas sem data (provável dado faltando)
    invalid  data em formato inesperado
    """
    check, date_field = rule["redcap_check_field"], rule["redcap_date_field"]
    fields = [check] if isinstance(check, str) else list(check)
    positive = rule.get("redcap_positive_value")
    raw_date = str(payload.get(date_field) or "").strip()

    if fields != [date_field]:
        answers = [str(payload.get(f) or "").strip() for f in fields]
        if positive:
            done = any(normalize(a) == normalize(positive) for a in answers)
        else:
            done = any(a and not is_negative(a) for a in answers)
        if not done:
            if all(answers):
                return "no", None, f"{fields} answered, but not as done"
            return "blank", None, f"check field {fields} is empty"
        if not raw_date:
            return "missing", None, f"date field {date_field} is empty but check field {fields} is filled"
    if not raw_date:
        return "blank", None, f"date field {date_field} is empty"
    iso_date = to_iso_date(raw_date)
    if not iso_date:
        return "invalid", None, f"unexpected date format in {date_field}"
    return "send", iso_date, ""
