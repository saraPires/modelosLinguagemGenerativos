"""
llm_client.py
=============
Cliente Ollama com saída estruturada por **JSON Schema**, escada de reparo e
cache endereçado por conteúdo.

Caminho de serving: Ollama HTTP, não ``transformers``+MPS. Medido nesta máquina:
o Metal reporta 5,3 GiB utilizáveis, então gemma3:4b (3,3 GB) + cache KV cabe e
qualquer modelo de 7-8B em Q4 não cabe. Além disso o Ollama >= 0.5 compila um
JSON Schema para gramática GBNF, o que torna a saída **estruturalmente
garantida** — melhor que ``format:"json"`` (que só garante *algum* JSON) e sem a
dependência extra do ``outlines``.

O cache é o melhor investimento de robustez do projeto: uma execução que morre
na nota 380/400 retoma de graça, reexecutar um estágio é instantâneo, mudar o
prompt invalida exatamente as entradas afetadas, e o notebook Colab pode ser
distribuído com o cache preenchido para que um avaliador veja resultados reais
sem rodar inferência.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

import requests

import config as C

# 600 s não bastava: a troca de modelo com OLLAMA_MAX_LOADED_MODELS=1 força
# descarregar e carregar 28 GB, e a primeira chamada depois da troca estourava o
# limite, derrubando uma execução de 12 h inteira. O custo de errar para cima é
# nulo; o de errar para baixo é a execução.
TIMEOUT = 1800


def cache_key(model: str, prompt: str, options: dict, schema: dict | None) -> str:
    blob = json.dumps({"m": model, "p": prompt, "o": options, "s": schema},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode()).hexdigest()


def _cache_path(key: str) -> Path:
    d = C.CACHE_DIR / "llm" / key[:2]
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{key}.json"


# Modelos servidos pelo backend **MLX** do Ollama não aceitam saída estruturada:
# tanto `format:"json"` quanto um JSON Schema devolvem
# `501 structured output is unavailable`. Só o backend GGUF (llama.cpp) tem a
# gramática. Em macoder isso separa os modelos em dois grupos: os três MLX
# pré-existentes (`qwen3.8:27b-mlx`, `qwen3.6:35b-a3b-coding-mxfp8`,
# `north-mini-code-1.0:mlx-bf16`) e os GGUF importados. Para que os MLX ainda
# participem da comparação, a chamada cai para prompt-only + reparo de JSON, e a
# **taxa de JSON inválido por backend passa a ser um resultado reportável** em
# vez de um erro silencioso.
_NO_SCHEMA: set[str] = set()


def supports_schema(model: str) -> bool:
    return model not in _NO_SCHEMA


def chat(model: str, prompt: str, *, system: str = "",
         schema: dict | None = None, options: dict | None = None,
         use_cache: bool = True) -> dict:
    """Uma chamada ao juiz. Devolve ``{content, cached, metrics, schema_used}``."""
    options = {**C.JUDGE_OPTIONS, **(options or {})}
    key = cache_key(model, system + "\x00" + prompt, options, schema)
    cp = _cache_path(key)
    if use_cache and cp.exists():
        d = json.loads(cp.read_text())
        d["cached"] = True
        return d

    msgs = ([{"role": "system", "content": system}] if system else []) + \
           [{"role": "user", "content": prompt}]

    want_schema = schema is not None and supports_schema(model)
    t0 = time.time()
    for attempt in (1, 2, 3, 4):
        payload: dict = {"model": model, "messages": msgs, "stream": False,
                         "options": options}
        if want_schema:
            payload["format"] = schema
        try:
            r = requests.post(f"{C.OLLAMA_URL}/api/chat", json=payload,
                              timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as exc:
            # Falha transitória de rede ou carga de modelo não deve matar um
            # lote de horas. Recuo exponencial e nova tentativa; só desiste
            # depois de esgotar as tentativas.
            if attempt == 4:
                raise
            wait = 15 * 2 ** (attempt - 1)
            print(f"    [llm] {type(exc).__name__} em {model}; "
                  f"nova tentativa em {wait}s ({attempt}/3)", flush=True)
            time.sleep(wait)
            continue
        if r.status_code == 501 and want_schema:
            # Backend sem gramática: lembrar e repetir sem schema.
            _NO_SCHEMA.add(model)
            want_schema = False
            continue
        r.raise_for_status()
        break
    body = r.json()
    out = {
        "content": body.get("message", {}).get("content", ""),
        "cached": False,
        "schema_used": want_schema,
        "metrics": {
            # O Ollama reporta os quatro: é o insumo direto da tabela de runtime.
            "prompt_tokens": body.get("prompt_eval_count"),
            "eval_tokens": body.get("eval_count"),
            "prompt_ms": (body.get("prompt_eval_duration") or 0) / 1e6,
            "eval_ms": (body.get("eval_duration") or 0) / 1e6,
            "wall_s": time.time() - t0,
        },
    }
    if use_cache:
        cp.write_text(json.dumps(out, ensure_ascii=False))
    return out


# --------------------------------------------------------------------------- #
# Escada de reparo                                                             #
# --------------------------------------------------------------------------- #
def parse_json(text: str) -> dict | None:
    """Tenta extrair um objeto JSON de uma resposta possivelmente suja.

    A gramática garante a *estrutura*, mas um modelo fraco ainda pode emitir
    cercas de markdown ou texto antes/depois. A escada custa nada e a taxa de
    acionamento é reportada por modelo — ela própria é um achado.
    """
    if not text:
        return None
    for cand in (text, text.strip().strip("`"),
                 re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)):
        try:
            v = json.loads(cand)
            if isinstance(v, dict):
                return v
        except Exception:
            pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, dict):
                return v
        except Exception:
            pass
    return None


def warm(model: str) -> bool:
    """Carrega o modelo e confirma que responde. **Chamar antes de cada lote.**

    Tira o custo de carregar dezenas de GB de dentro do limite de uma chamada
    individual: com `OLLAMA_MAX_LOADED_MODELS=1`, trocar de modelo descarrega e
    recarrega tudo, e foi exatamente isso que derrubou a primeira execução de
    n=215 na fronteira entre as fases.
    """
    try:
        t0 = time.time()
        chat(model, "ok", options={"num_predict": 1}, use_cache=False)
        print(f"    [llm] {model} pronto em {time.time()-t0:.0f}s", flush=True)
        return True
    except Exception as exc:
        print(f"    [llm] falha ao aquecer {model}: {type(exc).__name__}", flush=True)
        return False


def available_models() -> list[str]:
    try:
        r = requests.get(f"{C.OLLAMA_URL}/api/tags", timeout=10)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []
