"""
sampling.py
===========
Seleção de amostras reprodutível por **hash**, não por ``random_state``.

Por que hash e não ``df.sample(random_state=42)``:

- **Streamável.** A seleção é decidível por linha, sem materializar 3,3 GB.
- **Independente de ordem.** Reordenar o corpus não muda a amostra.
- **Estável sob mudança do corpus.** Se os ~1.900 registros perdidos forem
  recuperados algum dia, as notas já selecionadas continuam selecionadas.
- **Auditável.** Qualquer pessoa reproduz a amostra a partir do ``note_id``.

Agrupamento por paciente: 74,2% das notas vêm de pacientes com mais de uma nota
(145.071 sujeitos, média 2,27, máx. 89). Com ICC intra-paciente plausível de
~0,3, o efeito de desenho é ~1,38 e os erros-padrão ingênuos sairiam ~17% pequenos
demais. :func:`one_per_subject` elimina o agrupamento de vez, a custo
desprezível de n efetivo.
"""
from __future__ import annotations

from hashlib import blake2b

import pandas as pd

import config as C


def u(key: str, salt: str = C.HASH_SALT) -> float:
    """Uniforme determinística em [0,1) a partir de uma chave textual."""
    h = blake2b((key + salt).encode(), digest_size=8).hexdigest()
    return int(h, 16) / 2 ** 64


def u_series(keys: pd.Series, salt: str = C.HASH_SALT) -> pd.Series:
    return keys.astype(str).map(lambda k: u(k, salt))


def one_per_subject(df: pd.DataFrame, salt: str = C.HASH_SALT) -> pd.DataFrame:
    """Uma nota por sujeito — a de menor ``u``. Remove o agrupamento."""
    d = df.copy()
    d["_u"] = u_series(d["note_id"], salt)
    return (d.sort_values("_u")
             .drop_duplicates("subject_id", keep="first")
             .drop(columns="_u"))


def service_stratum(service: pd.Series) -> pd.Series:
    """Colapsa o serviço nos estratos de ``config.SERVICE_STRATA``."""
    named = set(C.SERVICE_STRATA) - {"OTHER"}
    return service.where(service.isin(named), "OTHER")


def stratified(df: pd.DataFrame, strata: dict[str, int] | None = None, *,
               salt: str = C.HASH_SALT, by_length: bool = True) -> pd.DataFrame:
    """Amostra estratificada por serviço com **pisos**, não proporcional.

    Alocação proporcional daria ORTHOPAEDICS n~132 e um IC de +-8,5% —
    inútil para a quebra por especialidade. Os pisos tornam a amostra
    desproporcional, então :func:`design_weights` devolve os pesos de desenho
    para estimar parâmetros populacionais (Horvitz-Thompson).

    ``by_length`` cruza cada estrato por tercil de tamanho da nota, garantindo
    dispersão de tamanho dentro de cada serviço.
    """
    strata = strata or C.SERVICE_STRATA
    d = df.copy()
    d["stratum"] = service_stratum(d["service"].astype(str))
    d["_u"] = u_series(d["note_id"], salt)

    if by_length:
        d["lentile"] = pd.qcut(d["text_len"], 3, labels=["s", "m", "l"],
                               duplicates="drop")
    else:
        d["lentile"] = "all"

    out = []
    for stratum, want in strata.items():
        sub = d[d["stratum"] == stratum]
        if sub.empty:
            continue
        cells = sub["lentile"].cat.categories if by_length else ["all"]
        per = max(1, want // max(len(cells), 1))
        for cell in cells:
            c = sub[sub["lentile"] == cell].nsmallest(per, "_u")
            out.append(c)
    res = pd.concat(out, ignore_index=True) if out else d.head(0)
    return res.drop(columns=["_u"])


def design_weights(sample: pd.DataFrame, population: pd.DataFrame) -> pd.Series:
    """Peso de desenho ``w_h = N_h / n_h`` por estrato, para estimativas HT."""
    pop = service_stratum(population["service"].astype(str)).value_counts()
    smp = sample["stratum"].value_counts()
    w = (pop / smp).dropna()
    return sample["stratum"].map(w)


def ht_mean(values: pd.Series, weights: pd.Series) -> float:
    """Média de Horvitz-Thompson: estimativa populacional da amostra pesada."""
    m = values.notna()
    return float((values[m] * weights[m]).sum() / weights[m].sum())


def ht_se(values: pd.Series, weights: pd.Series, strata: pd.Series) -> float:
    """Erro-padrão estratificado. Formula curta, melhor documentada no artigo
    do que a ausência de suporte a pesos de survey no ``statsmodels``."""
    import numpy as np
    total_w = weights.sum()
    var = 0.0
    for h in strata.unique():
        m = (strata == h) & values.notna()
        n_h = int(m.sum())
        if n_h < 2:
            continue
        w_h = float(weights[m].iloc[0])
        s2 = float(values[m].var(ddof=1))
        var += (w_h * n_h / total_w) ** 2 * s2 / n_h
    return float(np.sqrt(var))


def pilot(df: pd.DataFrame, n: int = C.N_PILOT, *, salt: str = C.HASH_SALT) -> pd.DataFrame:
    """Piloto congelado: os ``n`` menores ``u``. Usado para desenvolver prompt e
    rubrica e **excluído de toda análise reportada**."""
    d = df.copy()
    d["_u"] = u_series(d["note_id"], salt)
    return d.nsmallest(n, "_u").drop(columns="_u")


def exclude_pilot(df: pd.DataFrame, n: int = C.N_PILOT,
                  *, salt: str = C.HASH_SALT) -> pd.DataFrame:
    ids = set(pilot(df, n, salt=salt)["note_id"])
    return df[~df["note_id"].isin(ids)]
