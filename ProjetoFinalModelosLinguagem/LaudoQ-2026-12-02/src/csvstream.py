"""
csvstream.py
============
Leitura do CSV de 3,3 GB em uma única passada, rastreando o **offset de bytes**
de cada registro — o que permite acesso aleatório (~1 ms) a qualquer nota
depois, sem reprocessar o arquivo inteiro.

Dois detalhes não óbvios:

1. ``f.tell()`` é **inutilizável** dentro da iteração de ``csv.reader``: levanta
   ``OSError: telling position disabled by next() call``. A solução é
   interpor um gerador de linhas binárias que soma ``len(raw)`` por linha.
   O ``csv.reader`` consome linhas preguiçosamente e nunca lê além do
   terminador de registro, então após ``next(rdr)`` o contador **é** o fim do
   registro — e o início do próximo.

2. O arquivo é RFC4180 com campos entre aspas que contêm quebras de linha
   (as notas têm ~100 linhas cada). Dividir por ``\\n`` é inválido; o
   ``csv.reader`` trata isso corretamente, e a iteração binária só divide em
   ``\\n`` para contagem de bytes — o reencaixe dos registros é do parser.
"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from typing import Iterator

csv.field_size_limit(sys.maxsize)


class OffsetLineReader:
    """Gera linhas decodificadas, rastreando o offset de bytes após cada uma."""

    __slots__ = ("fb", "pos")

    def __init__(self, fb) -> None:
        self.fb = fb
        self.pos = 0

    def __iter__(self) -> Iterator[str]:
        for raw in self.fb:          # iteração binária: bufferizada, divide em \n
            self.pos += len(raw)
            yield raw.decode("utf-8", "replace")


def _require(path: Path) -> None:
    """Erro acionável em vez de FileNotFoundError cru.

    É o primeiro obstáculo de quem clona o repositório: os dados não o
    acompanham, por força do DUA, e a mensagem precisa dizer isso e o que fazer.
    """
    if path.exists():
        return
    import config as C
    raise SystemExit(
        f"\nCorpus não encontrado em:\n  {path}\n\n"
        f"Os dados do MIMIC-IV-Note não acompanham este repositório: o acordo de\n"
        f"uso do PhysioNet proíbe redistribuição. Aponte a variável de ambiente\n"
        f"para a sua própria cópia:\n\n"
        f"  export LAUDOQ_DATA_DIR=/caminho/que/contem/discharge.csv\n\n"
        f"Valor atual de LAUDOQ_DATA_DIR: {C.DATA_ROOT}\n")


def iter_records(path: Path, *, skip_header: bool = True):
    """Itera ``(row, start_offset, length)`` para cada registro do CSV.

    ``row`` é a lista de 8 campos. ``start_offset`` é a posição em bytes onde o
    registro começa, e ``length`` seu tamanho — juntos, a chave de acesso
    aleatório usada por :func:`read_record_at`.
    """
    _require(path)
    with open(path, "rb") as fb:
        ol = OffsetLineReader(fb)
        rdr = csv.reader(ol)
        if skip_header:
            next(rdr)
        start = ol.pos
        for row in rdr:
            end = ol.pos
            yield row, start, end - start
            start = end


def read_record_at(path: Path, offset: int, length: int) -> list[str]:
    """Lê um único registro pelo offset de bytes. Um seek + um read."""
    _require(path)
    with open(path, "rb") as f:
        f.seek(offset)
        blob = f.read(length)
    return next(csv.reader(io.StringIO(blob.decode("utf-8", "replace"))))


def read_many(path: Path, pairs) -> list[list[str]]:
    """Lê vários registros reaproveitando o mesmo descritor de arquivo."""
    out = []
    with open(path, "rb") as f:
        for offset, length in pairs:
            f.seek(offset)
            blob = f.read(length)
            out.append(next(csv.reader(io.StringIO(blob.decode("utf-8", "replace")))))
    return out
