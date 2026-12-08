# Integração REDCap → PoloTrial (IMPACT - T)

Webhook que recebe o **Data Entry Trigger (DET)** do REDCap (projeto PID 74) e sincroniza
voluntário, participante, visitas e datas de procedimentos no PoloTrial.
Arquitetura derivada de `integracao_imox` / `integracao_embrace`.

## Fluxo

```
REDCap (salva formulário) ──DET──▶ HTTPS (Lightsail) ──▶ webhook.py ──▶ dispatch.py ──▶ handler da visita
                                                                │
                                         visits_catalog.py (evento + instrumento → visita PoloTrial)
                                                                │
                                         sync_engine.py (participante, visita, procedimentos, executor)
```

1. O REDCap envia um POST por formulário salvo (`record`, `redcap_event_name`, `instrument`, `redcap_repeat_instance`).
2. O webhook valida `project_id` (e `token`, se configurado), responde 200 na hora e processa em segundo plano.
3. O `dispatch` escolhe o handler pelo catálogo; um lock por `record_id` evita duplicidades.
4. O handler lê o evento via API do REDCap e grava no PoloTrial de forma **idempotente**
   (reprocessar o mesmo registro não duplica nada).

## Mapeamento de visitas

| Evento REDCap | Instrumento | Visita PoloTrial | Handler |
|---|---|---|---|
| `visita_1_arm_1` | qualquer | VS/V1 | `v1_screening` – cria voluntário + participante |
| `visita_2_arm_1` | qualquer | VR/V2 - Baseline / Randomização | `v2_randomization` – + data de randomização |
| `visita_3_arm_1` / `visita_4_arm_1` | qualquer | V3 / VF/V4 | `generic` |
| `pk_1/2/3/4/8/16/20_semana(s)_arm_1` | qualquer | N semanas após a inserção... | `generic` |
| `eventos_nao_progra_arm_1` | `modulo_medico` | Não Programada | `repeatable` – uma visita por instância |
| `contato_telefonico_arm_1` | `modulo_consulta_telefonica` | CT | `repeatable` – só se `mod_ct_rev_1 = Sim` |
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
├── mappings/            # procedimentos, sexo, status, centros (site_maps.py)
├── config/config.py     # ← nomes de eventos, visitas, campos, braços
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
| `DEMOGRAPHICS MISSING` | V1 sem iniciais, nascimento ou sexo: voluntário ainda não criado (data de inclusão = `dados_pessoais_0`) |
| `INVALID DATE` | data do REDCap em formato inesperado |
| `PROTOCOL DEVIATION?` | data da visita/randomização sumiu do REDCap: **acionar o time de campo** |
| `MANUAL CLEAR NEEDED` | REDCap diz não realizado e o PoloTrial tem data: avaliar com o Financeiro e apagar à mão |
| `EXECUTOR CONFLICT` | procedimento já tem outro executor: nada foi alterado, avaliar com o Financeiro |
| `DATE DIFFERS` | data do procedimento no REDCap diferente da já lançada no PoloTrial: nada foi alterado, avaliar com o Financeiro |
| `INCLUSION DATE CHANGED` | data de inclusão corrigida no PoloTrial para igualar ao REDCap |
| `VISIT NOT PERFORMED` | formulário Status da visita = Não: a visita não é marcada no PoloTrial |
| `PERSON NAME MISMATCH` | executor sem nome idêntico em `/pessoas` |
| `SITE NOT MAPPED` | DAG do record_id (ex.: `367` em `367-5`) sem centro em `mappings/site_maps.py` |
| `NO DATA` | REDCap não devolveu nada para o registro/evento/instância |
| `VOLUNTEER NAME MISMATCH` | a busca do PoloTrial só devolveu voluntários com outro nome |
| `SUMMARY` | totais por visita: enviados, já com data, não enviados, sem regra |

O log registra nomes de campos e ids, não o conteúdo dos payloads. Exceções podem incluir a
mensagem de erro devolvida pelo PoloTrial; trate os arquivos de log como confidenciais.

## Testes com ngrok (computador local, PoloTrial playground)

Na fase de testes o webhook roda no seu computador e o ngrok cria a URL pública para o REDCap.

1. `.env` com as credenciais do **playground** da PoloTrial.
2. Terminal 1: `uv run python run_webhook.py --port 8000`
3. Terminal 2: `ngrok http 8000` → copie a URL `https://....ngrok-free.app`.
   Com um domínio fixo do ngrok (`ngrok http --url=<dominio>.ngrok-free.app 8000`) a URL não muda entre sessões.
4. REDCap: Data Entry Trigger = `https://<url-do-ngrok>/redcap-impact-det`.
5. Conferir: `curl https://<url-do-ngrok>/health` e acompanhar `logs/sync.errors.log` / `logs/sync.log`.
   O painel do ngrok (http://127.0.0.1:4040) mostra cada DET recebido.

Cuidados:
- Sem `WEBHOOK_TOKEN`, a URL do ngrok fica aberta para qualquer pessoa: mantenha o ngrok ligado só durante os testes.
- O `data/state.db` local é só dos testes. **Não copie para a Lightsail**: na produção a integração começa com um banco vazio.
- Ao terminar, volte o Data Entry Trigger do REDCap para a URL de produção (passo 5 do deploy).
- O OneDrive pode travar arquivos em `logs/` e `data/` durante a sincronização; se aparecer erro de acesso, pause o OneDrive.

## Deploy (AWS Lightsail + domínio na GoDaddy)

```
REDCap ──DET──▶ https://<subdominio>/redcap-impact-det
                  │  DNS na GoDaddy: registro A → IP estático da Lightsail
                  ▼
        Lightsail: Caddy (HTTPS, portas 80/443) ──▶ webhook em 127.0.0.1:8000
```

Rode a integração em **um servidor só**: `data/state.db` liga cada instância do REDCap à sua visita
no PoloTrial, e duas cópias ativas processariam os triggers em dobro.

### 1. Lightsail
1. Criar uma instância **Linux (Ubuntu LTS)**. O plano mais simples basta.
2. *Networking* → criar um **IP estático** e associar à instância (sem ele o IP muda e o trigger quebra).
3. *Networking* → firewall IPv4:

   | Porta | Origem | Motivo |
   |---|---|---|
   | 22 (SSH) | só o seu IP | administração |
   | 80 (HTTP) | qualquer | emissão/renovação do certificado HTTPS |
   | 443 (HTTPS) | **só o IP do servidor do REDCap** (pedir à TI) | o trigger |

   Sem `WEBHOOK_TOKEN`, a restrição da porta 443 é a proteção da URL. A porta 8000 não é aberta.

### 2. GoDaddy (DNS)
Criar o subdomínio (ex.: `integracao.<dominio>`) com registro **A** → IP estático da Lightsail.
Conferir antes do passo 4: `nslookup integracao.<dominio>` deve devolver esse IP.

### 3. Aplicação
```bash
sudo adduser --system --group --home /opt/integracao_impact impact
sudo -u impact -H bash -lc 'curl -LsSf https://astral.sh/uv/install.sh | sh'
# copiar o projeto para /opt/integracao_impact (sem .venv, .env, logs/ e data/)
sudo -u impact -H bash -lc 'cd /opt/integracao_impact && ~/.local/bin/uv sync --no-dev'
```
Criar `/opt/integracao_impact/.env` com as credenciais de **produção**, `REDCAP_PROJECT_ID=74` e
`STATE_DB_PATH=/opt/integracao_impact/data/state.db`, e proteger: `sudo chmod 600 .env`.

Serviço `/etc/systemd/system/impact-webhook.service`:
```ini
[Unit]
Description=Integracao IMPACT - T (REDCap DET -> PoloTrial)
After=network-online.target

[Service]
User=impact
WorkingDirectory=/opt/integracao_impact
ExecStart=/opt/integracao_impact/.local/bin/uv run --no-dev python run_webhook.py --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now impact-webhook
curl http://127.0.0.1:8000/health
```

### 4. HTTPS (Caddy)
Instalar o Caddy ([instruções oficiais para Ubuntu](https://caddyserver.com/docs/install#debian-ubuntu-raspbian))
e deixar `/etc/caddy/Caddyfile` assim:
```
integracao.<dominio> {
    reverse_proxy 127.0.0.1:8000
}
```
`sudo systemctl reload caddy`. O certificado é emitido e renovado sozinho (precisa da porta 80 aberta).

### 5. REDCap
*Project Setup → Additional customizations → Data Entry Trigger*:
`https://integracao.<dominio>/redcap-impact-det`

### 6. Conferir e operar
- `curl https://integracao.<dominio>/health` (de um IP liberado na 443).
- Logs: `/opt/integracao_impact/logs/sync.errors.log` e `sync.log`; serviço: `journalctl -u impact-webhook -f`.
- Backup: *snapshot* automático da instância na Lightsail (inclui `data/state.db`).
- Atualizar o código: copiar os arquivos, `uv sync --no-dev` e `sudo systemctl restart impact-webhook`.

## Pendências de validação

Marcadas com `TODO(validar)` no código:

- Executor do TCLE (`consentimento_q18`) precisa bater com o nome em `/pessoas`. O mesmo vale para o da Consulta Médica (`mod_medico_executor`).

Limitações conhecidas: o REDCap não reenvia DETs com falha – erros ficam em `logs/sync.log`
(`DET FAILED`) e devem ser reprocessados pela CLI. A integração nunca apaga
dados no PoloTrial (Financeiro): apenas alerta no log. `data/state.db` guarda o vínculo entre
instâncias e visitas: não apague e faça backup.
