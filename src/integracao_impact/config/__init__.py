from __future__ import annotations

import os
from dataclasses import dataclass

# Re-exporta as constantes do estudo: `from integracao_impact.config import config`
from . import config  # noqa: F401


@dataclass(frozen=True)
class Settings:
    """Configuração de ambiente (segredos e URLs), lida do .env."""

    redcap_api_url: str
    redcap_api_key: str
    polotrial_api_url: str
    polotrial_username: str
    polotrial_password: str
    protocol_nickname: str = "IMPACT - T"
    # Segredo exigido na URL do DET (?token=...). Opcional: na Lightsail, a URL é protegida pelo firewall (porta 443 só para o REDCap).
    webhook_token: str = ""
    # Se definido, DETs de outros projetos REDCap são rejeitados.
    redcap_project_id: str = ""

    @staticmethod
    def from_env() -> "Settings":
        def must(name: str) -> str:
            value = os.getenv(name)
            if not value:
                raise RuntimeError(f"Environment variable '{name}' is required but not set.")
            return value.strip()

        return Settings(
            redcap_api_url=must("REDCAP_API_URL"),
            redcap_api_key=must("REDCAP_API_KEY"),
            polotrial_api_url=must("POLOTRIAL_API_URL"),
            polotrial_username=must("POLOTRIAL_API_USERNAME"),
            polotrial_password=must("POLOTRIAL_API_PASSWORD"),
            protocol_nickname=os.getenv("POLOTRIAL_PROTOCOL_NICKNAME", "IMPACT - T").strip(),
            webhook_token=os.getenv("WEBHOOK_TOKEN", "").strip(),
            redcap_project_id=os.getenv("REDCAP_PROJECT_ID", "").strip(),
        )
