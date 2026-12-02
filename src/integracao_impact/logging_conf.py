"""
Logging da integração.

- logs/sync.log         tudo a partir de LOG_LEVEL (INFO, ou DEBUG para detalhar cada decisão)
- logs/sync.errors.log  somente WARNING/ERROR (primeiro lugar para procurar problemas)

Linhas de um processamento trazem [det=... rec=... ev=...]: filtre pelo det para ver tudo dele.
Não registrar valores clínicos, payloads, senhas ou tokens (apenas nomes de campos e ids).
"""
from __future__ import annotations

import logging
import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterator

LOG_FORMAT = "%(asctime)s %(levelname)-7s [%(det_ctx)s] %(name)s:%(lineno)d - %(message)s"

_det_ctx: ContextVar[str] = ContextVar("det_ctx", default="-")


def _clean(value: object) -> str:
    """Valores vindos do DET não podem quebrar a linha do log."""
    return "".join(c if c.isprintable() else "?" for c in str(value))[:80]


def new_det_id() -> str:
    return uuid.uuid4().hex[:8]


@contextmanager
def log_context(*, det_id: str, record_id: str, event_name: str) -> Iterator[None]:
    """Identifica, em todas as linhas de log, qual DET está sendo processado."""
    token = _det_ctx.set(f"det={det_id} rec={_clean(record_id)} ev={_clean(event_name)}")
    try:
        yield
    finally:
        _det_ctx.reset(token)


class _ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.det_ctx = _det_ctx.get()
        return True


def setup_logging(log_path: str | None = None, level: str | None = None) -> None:
    """Console + arquivos rotativos (10 MB x 10). Caminho via LOG_PATH, nível via LOG_LEVEL."""
    log_path = log_path if log_path is not None else os.getenv("LOG_PATH", "logs/sync.log")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_path:
        path = Path(log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(path, maxBytes=10_000_000, backupCount=10, encoding="utf-8"))
        errors = RotatingFileHandler(
            path.with_name(f"{path.stem}.errors{path.suffix}"),
            maxBytes=10_000_000, backupCount=10, encoding="utf-8", delay=True,
        )
        errors.setLevel(logging.WARNING)
        handlers.append(errors)
    for handler in handlers:
        handler.addFilter(_ContextFilter())

    level = (level or os.getenv("LOG_LEVEL") or "INFO").upper()
    logging.basicConfig(level=level, format=LOG_FORMAT, handlers=handlers, force=True)

    # Em DEBUG estas bibliotecas registrariam URLs com parâmetros (ex.: nomes de pessoas)
    for noisy in ("urllib3", "httpx", "httpcore", "multipart", "python_multipart", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
