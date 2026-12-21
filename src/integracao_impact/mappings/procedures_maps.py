from typing import Any, Dict, List

# redcap_positive_value: única resposta que envia a data ("Não", "NA" etc. nunca enviam).
# Sem redcap_positive_value (texto, datas, 200mg/300mg...): basta o campo estar preenchido.

PROCEDURES_MAP: List[Dict[str, Any]] = [
    # ============ CONSENTIMENTO / ANAMNESE / DEMOGRAFIA ============
    {
        "procedure_name": r"Termo\s+de\s+Consentimento\s+Livre\s+e\s+[Ee]sclarecido\s+\(TCLE\)",
        "co_procedimento": "244",
        "redcap_check_field": "consentimento_2", # 1=Consentimento, 2=Reconsentimento
        "redcap_date_field": "consentimento_9"   # Data da aplicação
    },
    {
        "procedure_name": r"Avalia[cç][aã]o\s+dos\s+crit[eé]rios\s+de\s+elegibilidade",
        "redcap_check_field": "randomizacao_1",  # O participante atende todos os requerimentos dos critérios de inclusão?
        "redcap_positive_value": "Sim",
        "redcap_date_field": "randomizacao_dt"
    },
    {
        "procedure_name": r"Hist[oó]rico\s+m[eé]dico",
        "redcap_check_field": "mod_medico_hit_hipog_1", # Histórico de TRT Prévia
        "redcap_positive_value": "Sim",
        "redcap_date_field": "mod_medico_dt_visita"
    },
    {
        "procedure_name": r"Exame\s+f[ií]sico\s*/\s*Avalia[cç][aã]o\s+de\s+sintomas",
        "redcap_check_field": "mod_medico_ex_fisico_1", # Circunferência de cintura (primeiro campo de exame)
        "redcap_date_field": "mod_medico_ex_fisico_dth"
    },
    {
        "procedure_name": r"Sinais\s+vitais",
        "redcap_check_field": "mod_medico_sin_vitais_1", # Os sinais vitais foram coletados após 5 min?
        "redcap_positive_value": "Sim",
        "redcap_date_field": "mod_medico_sin_vitais_dth"
    },
    {
        "procedure_name": r"Dados\s+demogr[aá]ficos",
        "redcap_check_field": "dados_pessoais_1_1", # Iniciais
        "redcap_date_field": "dados_pessoais_0"     # Data da visita (demografia)
    },

    # ============ MEDICAÇÕES / ORIENTAÇÕES / RANDOMIZAÇÃO ============
    {
        "procedure_name": r"Uso\s+de\s+medica[cç][oõ]es\s+pr[eé]vias\s+e\s+concomitantes",
        "redcap_check_field": "nome_medicacao_concomit",
        "redcap_date_field": "medicacao_dt_visita"
    },
    {
        "procedure_name": r"Orienta[cç][aã]o\s+quanto\s+ao\s+uso\s+de\s+m[eé]todos\s+contraceptivos",
        "redcap_check_field": "mod_medico_rev_contracep_2", # Foi orientado a utilizar métodos contraceptivos?
        "redcap_positive_value": "Sim",
        "redcap_date_field": "mod_medico_dt_visita"
    },
    {
        "procedure_name": r"Randomiza[cç][aã]o",
        "redcap_check_field": "randomizacao_3", # Randomização (200mg/300mg)
        "redcap_date_field": "randomizacao_dt"
    },
    {
        "procedure_name": r"Inser[cç][aã]o\s+de\s+implante\s+bioabsorv[ií]vel",
        "redcap_check_field": "mod_medico_randomizacao_2", # Quantos implantes foram inseridos
        "redcap_date_field": "mod_medico_randomizacao_3"   # Data e hora da inserção
    },

    # ============ LABORATÓRIO - PERFIL GERAL / METABÓLICO ============
    # Nota: As variáveis abaixo contêm o erro de digitação "coodenacao" propositalmente, conforme o CSV.
    {
        "procedure_name": r"Ant[ií]geno\s+Prost[aá]tico\s+Espec[ií]fico\s+\(PSA\)\s+total",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_2",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_2"
    },
    {
        "procedure_name": r"AST\s*/\s*TGO",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_5",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_5"
    },
    {
        "procedure_name": r"ALT\s*/\s*TGP",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_6",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_6"
    },
    {
        "procedure_name": r"gama\s+glutamil\s+transferase\s+\(Gama\s+GT\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_7",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_7"
    },
    {
        "procedure_name": r"Fosfatase\s+Alcalina\s+\(FA\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_8",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_8"
    },
    {
        "procedure_name": r"Bilirrubina\s+total",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_9",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_9"
    },
    {
        "procedure_name": r"Creatinina\s+s[eé]rica",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_10",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_10"
    },
    {
        "procedure_name": r"Ur[eé]ia\s+s[eé]rica",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_12",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_12"
    },
    {
        "procedure_name": r"Glicose\s+em\s+Jejum",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_13",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_13"
    },
    {
        "procedure_name": r"Hemoglobina\s+Glicada",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_4", # HbA1c
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_4"
    },
    {
        "procedure_name": r"Colesterol\s+Total",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_14",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_14"
    },
    {
        "procedure_name": r"LDL-c",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_15",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_15"
    },
    {
        "procedure_name": r"HDL-c",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_16",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_16"
    },
    {
        "procedure_name": r"Triglicer[ií]deos",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_17",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_17"
    },
    {
        "procedure_name": r"Prote[ií]na\s+C\s+Reativa\s+\(PCR\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_18",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_18"
    },
    
    # ============ LABORATÓRIO - PERFIL HEMATOLÓGICO ============
    {
        "procedure_name": r"Hemoglobina(?!\s+Glicada)", # Evita conflito com HbA1c
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_19",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_19"
    },
    {
        "procedure_name": r"Hemat[oó]crito",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_3",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_3"
    },
    {
        "procedure_name": r"[EÉ]ritr[oó]citos",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_20",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_20"
    },
    {
        "procedure_name": r"Leuc[oó]citos\s+totais\s+e\s+Diferencial",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_21", # Usando campo de Leucócitos totais
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_21"
    },
    {
        "procedure_name": r"Plaquetas",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_23",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_23"
    },

    # ============ LABORATÓRIO - PERFIL HORMONAL / PK ============
    {
        "procedure_name": r"Testosterona\s+Total\s*-\s*LC-MS/MS",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_1a", # Campo da V1
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_11"  # codebook 21/12: dt_1 removido
    },
    {
        "procedure_name": r"Testosterona\s+Total\s*-\s*LC-MS/MS",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_1b", # V2/V3/V4 e PK (só aparece se coleta de PK = Sim)
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_1a_60"  # codebook 21/12: dt_1 removido
    },
    {
        "procedure_name": r"Estradiol\s+Total",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_27",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_27"
    },
    {
        "procedure_name": r"DHT\s+\(di-hidrotestosterona\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_28",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_28"
    },
    {
        "procedure_name": r"SHBG\s+\(globulina\s+ligadora\s+de\s+horm[oô]nios\s+sexuais\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_29",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_29"
    },
    {
        "procedure_name": r"LH\s+\(horm[oô]nio\s+luteinizante\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_30",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_30"
    },
    {
        "procedure_name": r"FSH\s+\(horm[oô]nio\s+fol[ií]culo-estimulante\)",
        "co_procedimento": "129",
        "redcap_check_field": "coodenacao_labexames_31",
        "redcap_positive_value": "Coletado",
        "redcap_date_field": "coodenacao_labexames_dt_32" # Sim, o CSV diz dt_32!
    },
    {
        "procedure_name": r"Concentra[cç][aã]o\s+s[eé]rica\s+de\s+testosterona\s+total\s+e\s+farmacocin[eé]tica\s+\(PK\)",
        "redcap_check_field": "coodenacao_labexames_32", 
        "redcap_positive_value": "Sim",
        "redcap_date_field": "coordenacao_dt_visita" # Não tem campo de data específico, usa a da visita
    },

    # ============ EVENTOS / QUESTIONÁRIOS / SATISFAÇÃO / DESCONTINUAÇÃO ============
    {
        "procedure_name": r"Monitoramento\s+de\s+eventos\s+adversos",
        "redcap_check_field": "mod_medico_rev_dados_1", # Relatou algum Evento Adverso?
        "redcap_positive_value": "Sim",
        "redcap_date_field": "mod_medico_dt_visita"
    },
    {
        "procedure_name": r"Question[aá]rio\s+Quociente\s+Sexual\s+\(QS-M\)",
        "redcap_check_field": "coodenacao_revisao_2",
        "redcap_positive_value": "Sim",
        "redcap_date_field": "coordenacao_dt_visita"
    },
    {
        "procedure_name": r"Question[aá]rio\s+sobre\s+Sa[uú]de\s+do\s+Paciente-9\s+\(PHQ-9\)",
        "redcap_check_field": "coodenacao_revisao_3",
        "redcap_positive_value": "Sim",
        "redcap_date_field": "coordenacao_dt_visita"
    },
    {
        "procedure_name": r"Avalia[cç][aã]o\s+da\s+satisfa[cç][aã]o\s+do\s+participante",
        "redcap_check_field": "coodenacao_revisao_4",
        "redcap_positive_value": "Sim",
        "redcap_date_field": "coordenacao_dt_visita"
    },
    {
        "procedure_name": r"Avalia[cç][aã]o\s+dos\s+crit[eé]rios\s+de\s+descontinua[cç][aã]o\s+do\s+estudo",
        # Ao menos um "Sim" envia a data; os quatro "Não" = segue no estudo (sem data)
        "redcap_check_field": [
            "mod_medico_descontinuacao_1", "mod_medico_descontinuacao_2",
            "mod_medico_descontinuacao_3", "mod_medico_descontinuacao_4",
        ],
        "redcap_positive_value": "Sim",
        "redcap_date_field": "mod_medico_dt_visita"
    },

    # ============ ATENDIMENTO / REFERENCIAMENTO / REEMBOLSO ============
    {
        "procedure_name": r"Consulta\s+M[eé]dica",
        "co_procedimento": "70",
        "redcap_check_field": "mod_medico_dt_visita", # O formulário médico em si atua como check
        "redcap_date_field": "mod_medico_dt_visita"
    },
    {
        "procedure_name": r"Referenciamento\s+M[eé]dico",
        "redcap_check_field": "", # Sem campo específico no CSV
        "redcap_date_field": ""
    },
    {
        "procedure_name": r"Referenciamento\s+Comercial",
        "redcap_check_field": "", # Sem campo específico no CSV
        "redcap_date_field": ""
    },
    {
        "procedure_name": r"Reembolso",
        "redcap_check_field": "", # Sem campo específico no CSV
        "redcap_date_field": ""
    },
]