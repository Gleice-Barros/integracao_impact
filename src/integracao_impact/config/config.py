"""
Configuração do estudo IMPACT - T (REDCap PID 74 -> PoloTrial).

Fonte dos nomes REDCap: docs/Impact_DataDictionary.csv e "Impact _ REDCap.pdf"
(grade evento x instrumento). Itens marcados com  # TODO(validar)  dependem
de confirmação no PoloTrial / com a equipe antes de ir para produção.
"""

# =============================================================================
# Eventos REDCap  (nome único -> ID do evento)
# =============================================================================
V1_EVENT_NAME = "visita_1_arm_1"            # 672
V2_EVENT_NAME = "visita_2_arm_1"            # 673
V3_EVENT_NAME = "visita_3_arm_1"            # 674
V4_EVENT_NAME = "visita_4_arm_1"            # 675
# PK_PRE_INSERTION_EVENT_NAME = "pk_preinsercao_arm_1"  # 676 - sem instrumentos
# PK_T0_EVENT_NAME = "pk_t0_arm_1"            # 677 - sem instrumentos (coleta T0 = V2)
PK_W1_EVENT_NAME = "pk_1_semana_arm_1"      # 678
PK_W2_EVENT_NAME = "pk_2_semanas_arm_1"     # 679
PK_W3_EVENT_NAME = "pk_3_semanas_arm_1"     # 692
PK_W4_EVENT_NAME = "pk_e_perfil_hormon_arm_1"    # 680 - "PK e Perfil hormonal 4 semanas"
PK_W8_EVENT_NAME = "pk_e_perfil_hormon_arm_1b"   # 681 - "PK e Perfil hormonal 8 semanas"
# PK_W12_EVENT_NAME = "pk_12_semanas_arm_1"   # 682 - sem instrumentos (coleta 12 sem. = V3)
PK_W16_EVENT_NAME = "pk_e_perfil_hormon_arm_1c"  # 683 - "PK e Perfil hormona 16 semanas"
PK_W20_EVENT_NAME = "pk_e_perfil_hormon_arm_1d"  # 684 - "PK e Perfil hormona 20 semanas"
# PK_W24_EVENT_NAME = "pk_24_semanas_arm_1"   # 685 - sem instrumentos (coleta 24 sem. = V4)
NP_EVENT_NAME = "eventos_nao_progra_arm_1"  # 686
CT_EVENT_NAME = "contato_telefonico_arm_1"  # contato telefônico (evento próprio, repetível)

# Instrumentos usados no roteamento do evento não programado e do contato telefônico
INSTRUMENT_MEDICO = "modulo_medico"
INSTRUMENT_CONSULTA_TELEFONICA = "modulo_consulta_telefonica"

# =============================================================================
# Visitas PoloTrial (campo nome_tarefa)
# =============================================================================
V1_POLOTRIAL_EVENT_NAME = "VS/V1"
V2_POLOTRIAL_EVENT_NAME = "VR/V2 - Baseline / Randomização"
V3_POLOTRIAL_EVENT_NAME = "V3"
V4_POLOTRIAL_EVENT_NAME = "VF/V4"
W1_POLOTRIAL_EVENT_NAME = "1 Semana após a inserção do implante de testosterona"
W2_POLOTRIAL_EVENT_NAME = "2 Semanas após a inserção do implante de testosterona"
W3_POLOTRIAL_EVENT_NAME = "3 Semanas após a inserção do implante de testosterona"
W4_POLOTRIAL_EVENT_NAME = "4 Semanas após a inserção do implante de testosterona"
W8_POLOTRIAL_EVENT_NAME = "8 Semanas após a inserção do implante de testosterona"
W16_POLOTRIAL_EVENT_NAME = "16 Semanas após a inserção do implante de testosterona"
W20_POLOTRIAL_EVENT_NAME = "20 Semanas após a inserção do implante de testosterona"
VNP_POLOTRIAL_EVENT_NAME = "Não Programada"
CT_POLOTRIAL_EVENT_NAME = "CT"

# Formulário "Status da visita": "Não" = visita não realizada (não é marcada no PoloTrial)
VISITA_REALIZADA = "visita_realizada"

# Status de visita PoloTrial: 20 = Realizada
VISIT_STATUS_DONE = 20

# Tempo máximo (s) aguardando o PoloTrial gerar a agenda após criar o participante
AGENDA_WAIT_TIMEOUT_S = 60
AGENDA_WAIT_INTERVAL_S = 5

# =============================================================================
# Centro / Protocolo / Braços PoloTrial
# =============================================================================
# Centros: mappings/site_maps.py
# Braço em que o participante é criado na V1
SCREENING_ARM_NAME = "IMPACT-T Protocolo Emenda 1"

# Mudança de braço na randomização (V2): rótulo/código REDCap de randomizacao_3 -> nome do braço PoloTrial.
# Vazio = participante permanece no braço atual; apenas data_randomizacao é enviada.
# Decisão (B6/B12): 200mg/300mg é classificação da randomização, não braço, e não vai para o PoloTrial.
RANDOMIZATION_ARMS: dict[str, str] = {
    # "200mg": "IMPACT-T Protocolo Emenda 1 - 200mg",
    # "300mg": "IMPACT-T Protocolo Emenda 1 - 300mg",
}

# Status inicial do participante criado na V1 (540 = Triagem)
INITIAL_PARTICIPANT_STATUS = "540"

# =============================================================================
# Variáveis REDCap
# =============================================================================
NOME = "record_id"               # voluntário é identificado pelo record_id
INICIAIS = "dados_pessoais_1_1"
DT_NASCIMENTO = "dados_pessoais_4"
GENERO = "dados_pessoais_5"
PARTICIPANT_ID = "record_id"
NUMERO_SCREENING = "record_id"
# Data de inclusão = "Data da visita" da demografia (V1); se vazia, a data da visita V1
DT_INCLUSAO = "dados_pessoais_0"

# Datas de visita (o primeiro campo preenchido é usado)
VISIT_DATE_FIELDS_MEDICO = ["mod_medico_dt_visita", "coordenacao_dt_visita"]
VISIT_DATE_FIELDS_COORDENACAO = ["coordenacao_dt_visita"]

# Randomização (V2) (NÃO TERÁ MAIS DE UM BRAÇO? cOMO FICA A SELEÇÃO?)
RANDOMIZACAO = "randomizacao_3"   # 1=200mg, 2=300mg
DT_RANDOMIZACAO = "randomizacao_dt"

# Contato placeholder exigido pelo PoloTrial ao criar voluntário (não enviamos telefone real)
VOLUNTEER_PLACEHOLDER_CONTACT = "11111111111"

# Status do participante (events/status_update.py).
# O formulário existe em um único evento; é reconhecido pelo nome. Vazio = desligado.
PARTICIPANT_STATUS_INSTRUMENT = "status_do_participante_de_pesquisa_no_estudo"
PARTICIPANT_STATUS = "status_pp_status"
