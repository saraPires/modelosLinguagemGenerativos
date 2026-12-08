"""
config.py
=========
Configuração central do projeto **LaudoQ** — avaliação da qualidade de laudos
médicos (resumos de alta) com modelos de linguagem abertos.

Corpus: MIMIC-IV-Note v2.2 ``discharge.csv`` (PhysioNet), recuperado byte-a-byte
de um gzip corrompido — ver ``RECOVERY_REPORT.md`` no diretório de dados.
329.877 registros, todos ``note_type=DS``.

Autores: Rodrigo Madera, Sara Regina, Tiago Carvalho — Mestrado em Computação
Aplicada (Modelos de Linguagem),
Universidade Presbiteriana Mackenzie.
"""
from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------- #
# Caminhos                                                                     #
# --------------------------------------------------------------------------- #
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# Os dados do MIMIC NÃO vivem no repositório (DUA do PhysioNet proíbe
# redistribuição). Resolvemos via variável de ambiente, com fallback para o
# layout atual da máquina do autor.
DATA_ROOT: Path = Path(
    os.environ.get("LAUDOQ_DATA_DIR", PROJECT_ROOT.parent.parent / "Datasets")
).resolve()

RAW_CSV: Path = DATA_ROOT / "discharge.csv"
RECOVERY_REPORT: Path = DATA_ROOT / "100_Recovered" / "RECOVERY_REPORT.md"

DATA_DIR: Path = PROJECT_ROOT / "data"
FIXTURE_DIR: Path = DATA_DIR / "fixture"
INTERIM_DIR: Path = DATA_DIR / "interim"
PROCESSED_DIR: Path = DATA_DIR / "processed"
RESOURCES_DIR: Path = DATA_DIR / "resources"
CACHE_DIR: Path = DATA_DIR / "cache"
FIGURES_DIR: Path = PROJECT_ROOT / "figures"
TABLES_DIR: Path = PROJECT_ROOT / "tables"
PAPER_DIR: Path = PROJECT_ROOT / "paper"

NOTES_INDEX: Path = INTERIM_DIR / "notes_index.parquet"
DX_ITEMS: Path = INTERIM_DIR / "dx_items.parquet"
ITEM_FEATURES: Path = INTERIM_DIR / "item_features.parquet"
ICD_TABLE: Path = RESOURCES_DIR / "icd10cm.parquet"
ICD_GROUND: Path = INTERIM_DIR / "icd_ground.parquet"
DEGRADED: Path = INTERIM_DIR / "degraded_variants.parquet"
SCORES: Path = PROCESSED_DIR / "scores.parquet"


def ensure_dirs() -> None:
    for d in (FIXTURE_DIR, INTERIM_DIR, PROCESSED_DIR, RESOURCES_DIR,
              CACHE_DIR, FIGURES_DIR, TABLES_DIR, PAPER_DIR):
        d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# Reprodutibilidade                                                            #
# --------------------------------------------------------------------------- #
SEED: int = 42
# Sal da seleção por hash. Versionado: mudar isto muda TODAS as amostras.
HASH_SALT: str = "dxq-2026-v1"

# --------------------------------------------------------------------------- #
# Esquema do CSV bruto                                                         #
# --------------------------------------------------------------------------- #
CSV_COLUMNS: list[str] = [
    "note_id", "subject_id", "hadm_id", "note_type",
    "note_seq", "charttime", "storetime", "text",
]
N_ROWS_EXPECTED: int = 329_877          # verificado por varredura completa
N_ROWS_PUBLISHED: int = 331_794         # MIMIC-IV-Note v2.2 publica este total

# --------------------------------------------------------------------------- #
# Procedência da recuperação                                                   #
# --------------------------------------------------------------------------- #
# O prefixo íntegro termina no byte abaixo; o primeiro registro da cauda
# ressincronizada é 19476301-DS-12. Uma comparação de inteiros sobre o offset
# que já temos basta para rotular a região — não precisa de tabela de lookup.
RECOVERY_TAIL_START_BYTE: int = 3_320_259_973
RECOVERY_PREFIX_LAST_NOTE: str = "19418948-DS-29"
RECOVERY_TAIL_FIRST_NOTE: str = "19476301-DS-12"
N_PREFIX_EXPECTED: int = 312_214
N_TAIL_EXPECTED: int = 17_663

# --------------------------------------------------------------------------- #
# Cabeçalhos canônicos das seções                                              #
# --------------------------------------------------------------------------- #
# Fonte única de verdade para a segmentação. O truque que faz a segmentação
# funcionar: ancorar no cabeçalho literal e cortar no PRÓXIMO cabeçalho
# CONHECIDO. Um regex ingênuo ``^[A-Z].*:`` quebra em subcabeçalhos internos
# ("Primary Diagnosis:") e relata falsamente 27% de seções de diagnóstico
# vazias — a taxa verdadeira é 0%.
CANONICAL_HEADINGS: list[str] = [
    "Name",
    "Unit No",
    "Admission Date",
    "Discharge Date",
    "Date of Birth",
    "Sex",
    "Service",
    "Allergies",
    "Attending",
    "Chief Complaint",
    "Major Surgical or Invasive Procedure",
    "History of Present Illness",
    "Past Medical History",
    "Social History",
    "Family History",
    "Physical Exam",
    "Pertinent Results",
    "Brief Hospital Course",
    "Medications on Admission",
    "Discharge Medications",
    "Discharge Disposition",
    "Facility",
    "Discharge Diagnosis",
    "Discharge Condition",
    "Discharge Instructions",
    "Followup Instructions",
]

# As 11 seções "centrais" usadas na métrica de completude estrutural (D1).
CORE_SECTIONS: list[str] = [
    "Chief Complaint",
    "Major Surgical or Invasive Procedure",
    "History of Present Illness",
    "Past Medical History",
    "Physical Exam",
    "Pertinent Results",
    "Brief Hospital Course",
    "Discharge Medications",
    "Discharge Diagnosis",
    "Discharge Condition",
    "Discharge Instructions",
]

# Seções que compõem o pacote de evidência enviado ao juiz (L2).
EVIDENCE_SECTIONS: list[str] = [
    "Chief Complaint",
    "History of Present Illness",
    "Past Medical History",
    "Brief Hospital Course",
]

# --------------------------------------------------------------------------- #
# Parser da seção de diagnóstico                                              #
# --------------------------------------------------------------------------- #
# Largura do hard-wrap do MIMIC. Medido: p99 das linhas de diagnóstico = 64
# caracteres e 0,0% >= 66. Uma linha >= WRAP_WIDTH seguida por linha iniciando
# em minúscula e sem marcador é continuação da anterior.
WRAP_WIDTH: int = 58

# --------------------------------------------------------------------------- #
# Modelos (todos abertos; nenhum dado sai da máquina)                          #
# --------------------------------------------------------------------------- #
OLLAMA_URL: str = os.environ.get("OLLAMA_URL", "http://localhost:11434")

# Painel de juízes. O experimento limpo de especialização é
# gemma3:4b  vs  medgemma-4b-it — mesma arquitetura, mesmo tamanho, só o
# pós-treino médico difere. Comparar MedGemma-4B com um modelo geral de 7B
# confundiria especialização com tamanho.
JUDGE_MODELS: dict[str, dict] = {
    "gemma3:270m":  {"params_b": 0.27, "license": "Gemma Terms",  "role": "piso"},
    "gemma3:1b":    {"params_b": 1.0,  "license": "Gemma Terms",  "role": "geral pequeno"},
    "qwen2.5:1.5b": {"params_b": 1.5,  "license": "Apache-2.0",   "role": "geral pequeno"},
    "gemma3:4b":    {"params_b": 4.0,  "license": "Gemma Terms",  "role": "controle (geral)"},
    "medgemma:4b":  {"params_b": 4.0,  "license": "HAI-DEF",      "role": "tratamento (médico)"},
}

# Opções de geração — determinismo tanto quanto o backend permite.
JUDGE_OPTIONS: dict = {
    "temperature": 0.0,
    "top_k": 1,
    "top_p": 1.0,
    "seed": SEED,
    "num_ctx": 4096,     # pacote de evidência cabe em 4096 com 0% de truncamento
    "num_predict": 512,
}

EMBED_MODELS: dict[str, str] = {
    "minilm":     "sentence-transformers/all-MiniLM-L6-v2",
    "pubmedbert": "NeuML/pubmedbert-base-embeddings",
    "qwen3":      "Qwen/Qwen3-Embedding-0.6B",
}

# --------------------------------------------------------------------------- #
# Amostragem                                                                   #
# --------------------------------------------------------------------------- #
N_PILOT: int = 200           # piloto congelado: desenvolvimento de prompt/rubrica
N_JUDGE: int = 3_000         # amostra estratificada principal
N_PARSER_GOLD: int = 300     # validação do parser (150 aleatórias + 150 difíceis)
N_HUMAN_CAL: int = 150       # calibração humana
N_REGION_CONTROL: int = 300  # por braço (prefixo vs cauda), balanceado

# Pisos por serviço: alocação proporcional daria ORTHOPAEDICS n~132 e um IC
# de +-8,5% inútil para a quebra por especialidade.
SERVICE_STRATA: dict[str, int] = {
    "MEDICINE": 900,
    "SURGERY": 450,
    "ORTHOPAEDICS": 300,
    "NEUROLOGY": 300,
    "CARDIOTHORACIC": 250,
    "NEUROSURGERY": 250,
    "OBSTETRICS/GYNECOLOGY": 200,
    "PSYCHIATRY": 200,
    "OTHER": 150,
}

# --------------------------------------------------------------------------- #
# Estilo dos gráficos                                                          #
# --------------------------------------------------------------------------- #
def setup_plot_style() -> None:
    import matplotlib as mpl
    mpl.rcParams.update({
        "figure.dpi": 110,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.labelsize": 10,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
    })
