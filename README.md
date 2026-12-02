# Integração REDCap → PoloTrial (IMPACT-T)

Webhook que recebe o **Data Entry Trigger (DET)** do REDCap (projeto PID 74) e sincroniza
voluntário, participante, visitas e datas de procedimentos no PoloTrial.
Arquitetura derivada de `integracao_imox` / `integracao_embrace`.

## Fluxo

```
REDCap (salva formulário) ──DET──▶ ngrok ──▶ webhook.py ──▶ dispatch.py ──▶ handler da visita
                                                                │
                                         visits_catalog.py (evento + instrumento → visita PoloTrial)
                                                                │
                                         sync_engine.py (participante, visita, procedimentos, executor)
```

1. O REDCap envia um POST por formulário salvo (`record`, `redcap_event_name`, `instrument`, `redcap_repeat_instance`).
2. O webhook valida `token` e `project_id`, responde 200 na hora e processa em segundo plano.
3. O `dispatch` escolhe o handler pelo catálogo; um lock por `record_id` evita duplicidades.
4. O handler lê o evento via API do REDCap e grava no PoloTrial de forma **idempotente**
   (reprocessar o mesmo registro não duplica nada).

## Mapeamento de visitas

| Evento REDCap | Instrumento | Visita PoloTrial | Handler |
|---|---|---|---|
| `visita_1_arm_1` | qualquer | VS/V1 | `v1_screening` – cria voluntário + participante |
| `visita_2_arm_1` | qualquer | VR/V2 - Baseline/Randomização | `v2_randomization` – + data de randomização |
| `visita_3_arm_1` / `visita_4_arm_1` | qualquer | V3 / VF/V4 | `generic` |
| `pk_1/2/3/4/8/16/20_semana(s)_arm_1` | qualquer | N semanas após a inserção... | `generic` |
| `eventos_nao_progra_arm_1` | `modulo_medico` | Não Programada | `repeatable` – uma visita por instância |
| `eventos_nao_progra_arm_1` | `modulo_consulta_telefonica` | CT | `repeatable` – só se `mod_ct_rev_1 = Sim` |
| `pk_preinsercao`, `pk_t0`, `pk_12`, `pk_24` | — | — | ignorado (evento sem formulários) |

Datas de visita: `mod_medico_dt_visita` (fallback `coordenacao_dt_visita`) nas visitas presenciais;
`coordenacao_dt_visita` nas coletas PK. Procedimentos: `mappings/procedures_maps.py`
(um mapa único; cada visita só envia os procedimentos que existem nela no PoloTrial).

## Estrutura

```
src/integracao_impact/
├── webhook.py           # FastAPI: /health e /redcap-impact-det
├── cli.py               # reprocessamento manual
├── dispatch.py          # roteamento + lock por participante
├── visits_catalog.py    # ← tabela evento/instrumento → visita (editar aqui)
├── sync_engine.py       # passos reutilizáveis
├── events/              # v1_screening, v2_randomization, generic_visit, repeatable_visit, status_update
├── mappings/            # procedimentos, sexo, status
├── config/config.py     # ← nomes de eventos, visitas, campos, centro, braços
├── polotrial_client.py / redcap_client.py
docs/Impact_DataDictionary.csv   # codebook usado pelos testes
tests/                           # fluxos com PoloTrial falso + validação do codebook + webhook
```

## Rodando localmente

```bash
uv sync                      # instala dependências (.venv)
cp .env.example .env         # preencha credenciais e WEBHOOK_TOKEN
uv run pytest                # 100+ testes, não acessam REDCap/PoloTrial
uv run python run_webhook.py --port 8000
```

Reprocessar um registro manualmente (útil após corrigir um erro):

```bash
uv run python -m integracao_impact.cli --record-id IMP-001 --event visita_1_arm_1
uv run python -m integracao_impact.cli --record-id IMP-001 --event eventos_nao_progra_arm_1 --instrument modulo_medico --repeat-instance 2
```

> OneDrive: se `uv sync` falhar com "Acesso negado" dentro de `.venv`, use `uv sync --inexact`
> ou pause a sincronização do OneDrive.

**Quando o codebook mudar:** substitua `docs/Impact_DataDictionary.csv` e rode `uv run pytest`;
o teste `test_codebook.py` aponta qualquer campo usado pela integração que deixou de existir.

## Debug e logs

- `logs/sync.errors.log`: só WARNING/ERROR. Comece por aqui.
- `logs/sync.log`: tudo. Cada linha de um processamento traz `[det=... rec=... ev=...]`;
  busque pelo `det` para ver todos os passos daquele formulário salvo.
- Detalhe máximo: `LOG_LEVEL=DEBUG` no `.env` (reinicie o webhook) ou `--debug` na CLI.

| Busque por | Significa |
|---|---|
| `DET FAILED` / `CLI SYNC FAILED` | processamento interrompido (traceback logo abaixo) |
| `UNMAPPED PROCEDURES` | procedimento do PoloTrial sem regra em `procedures_maps.py` |
| `NOT SENT` | procedimento não enviado e o motivo (DEBUG; WARNING se há check sem data) |
| `DEMOGRAPHICS MISSING` | V1 sem iniciais, nascimento ou sexo: voluntário ainda não criado |
| `INVALID DATE` | data do REDCap em formato inesperado |
| `PROTOCOL DEVIATION?` | data da visita/randomização sumiu do REDCap: **acionar o time de campo** |
| `MANUAL CLEAR NEEDED` | REDCap diz não realizado e o PoloTrial tem data: avaliar com o Financeiro e apagar à mão |
| `EXECUTOR CONFLICT` | procedimento já tem outro executor: nada foi alterado, avaliar com o Financeiro |
| `DATE DIFFERS` | data do procedimento no REDCap diferente da já lançada no PoloTrial: nada foi alterado, avaliar com o Financeiro |
| `INCLUSION DATE CHANGED` | data de inclusão corrigida no PoloTrial para igualar ao REDCap |
| `VISIT NOT PERFORMED` | formulário Status da visita = Não: a visita não é marcada no PoloTrial |
| `PERSON NAME MISMATCH` | executor sem nome idêntico em `/pessoas` |
| `NO DATA` | REDCap não devolveu nada para o registro/evento/instância |
| `VOLUNTEER NAME MISMATCH` | a busca do PoloTrial só devolveu voluntários com outro nome |
| `SUMMARY` | totais por visita: enviados, já com data, não enviados, sem regra |

O log registra nomes de campos e ids, não o conteúdo dos payloads. Exceções podem incluir a
mensagem de erro devolvida pelo PoloTrial; trate os arquivos de log como confidenciais.

## Deploy (servidor GoDaddy + ngrok)

Requer um servidor onde seja possível manter processos rodando (VPS / servidor dedicado com SSH).
Hospedagem compartilhada (cPanel) não suporta uvicorn + ngrok permanentes.

1. Copiar o projeto (sem `.venv` e sem `.env`), instalar `uv` e rodar `uv sync --no-dev`.
2. Criar o `.env` no servidor (credenciais de **produção** + `WEBHOOK_TOKEN` novo).
3. Serviço da aplicação (Linux, `/etc/systemd/system/impact-webhook.service`):
   ```ini
   [Service]
   WorkingDirectory=/opt/integracao_impact
   ExecStart=/root/.local/bin/uv run --no-dev python run_webhook.py --host 127.0.0.1 --port 8000
   Restart=always
   [Install]
   WantedBy=multi-user.target
   ```
4. Túnel ngrok com **domínio fixo** (senão a URL muda a cada reinício e o DET do REDCap quebra):
   `ngrok config add-authtoken <token>` e
   `ngrok service install --config ~/.config/ngrok/ngrok.yml` com
   ```yaml
   tunnels:
     impact:
       proto: http
       addr: 8000
       domain: <seu-dominio>.ngrok-free.app
   ```
5. No REDCap: *Project Setup → Additional customizations → Data Entry Trigger*:
   `https://<seu-dominio>.ngrok-free.app/redcap-impact-det?token=<WEBHOOK_TOKEN>`
6. Conferir: `curl https://<seu-dominio>.ngrok-free.app/health` e acompanhar `logs/sync.log`.

## Pendências de validação

Marcadas com `TODO(validar)` no código:

- Executor do TCLE (`consentimento_q18`) precisa bater com o nome em `/pessoas`. O mesmo vale para o da Consulta Médica (`mod_medico_executor`).

Limitações conhecidas: o REDCap não reenvia DETs com falha – erros ficam em `logs/sync.log`
(`DET FAILED`) e devem ser reprocessados pela CLI. A integração nunca apaga
dados no PoloTrial (Financeiro): apenas alerta no log. `data/state.db` guarda o vínculo entre
instâncias e visitas: não apague e faça backup.
