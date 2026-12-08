"""Regras de limpeza da Silver: funcoes puras, uma por tipo de sujeira do OLTP.

As inconsistencias tratadas aqui sao as documentadas em sql/oltp/README.md.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

NULL_TEXTS = frozenset({"", "NULL", "NONE", "N/A", "NAN"})
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")

CANAIS = {"WEBSITE": "WEBSITE", "APP_MOBILE": "APP_MOBILE", "APP_MOBIL": "APP_MOBILE"}
FORMAS_PAGAMENTO = {
    "PIX": "PIX",
    "CARTAO_CREDITO": "CARTAO_CREDITO",
    "CARTAO_DEBITO": "CARTAO_DEBITO",
    "BOLETO": "BOLETO",
}
TIPOS_PESSOA = {"F": "PF", "J": "PJ"}

_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_SLASH = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
_DASH_BR = re.compile(r"^(\d{2})-(\d{2})-(\d{4})$")


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def clean_text(value: Any) -> str | None:
    """Apara espacos e converte os 'NULL' textuais do ERP em nulo de verdade."""
    if is_missing(value):
        return None
    text = str(value).strip()
    return None if text.upper() in NULL_TEXTS else text


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_code(value: Any) -> str | None:
    """'Cartao Credito', 'cartao_credito' e 'CARTÃO-CRÉDITO' -> 'CARTAO_CREDITO'."""
    text = clean_text(value)
    if text is None:
        return None
    code = re.sub(r"[^A-Z0-9]+", "_", strip_accents(text).upper())
    return code.strip("_") or None


def normalize_domain(value: Any, domain: dict[str, str]) -> tuple[str | None, bool]:
    """Mapeia para o dominio canonico. Retorna (valor, conhecido)."""
    code = normalize_code(value)
    if code is None:
        return None, True
    if code in domain:
        return domain[code], True
    return code, False


@dataclass(frozen=True)
class ParsedDate:
    value: date | None
    status: str  # ok | ambiguous | invalid | null


def parse_date(value: Any, slash_order: str = "MDY") -> ParsedDate:
    """Converte as datas em texto do ERP (formatos mistos).

    - ``AAAA-MM-DD`` (ISO) e ``DD-MM-AAAA``: sem ambiguidade.
    - ``xx/yy/AAAA``: se um dos lados passa de 12 o formato e deduzido; se ambos
      cabem como mes, a data e ambigua e segue ``slash_order`` (MDY para pedidos e
      pagamentos, cujo gerador usa mm/dd na maioria das vezes; DMY para cadastros).
    """
    text = clean_text(value)
    if text is None:
        return ParsedDate(None, "null")
    try:
        if match := _ISO.match(text):
            year, month, day = (int(g) for g in match.groups())
            return ParsedDate(date(year, month, day), "ok")
        if match := _DASH_BR.match(text):
            day, month, year = (int(g) for g in match.groups())
            return ParsedDate(date(year, month, day), "ok")
        if match := _SLASH.match(text):
            first, second, year = (int(g) for g in match.groups())
            if first > 12:
                return ParsedDate(date(year, second, first), "ok")
            if second > 12:
                return ParsedDate(date(year, first, second), "ok")
            month, day = (first, second) if slash_order == "MDY" else (second, first)
            status = "ok" if first == second else "ambiguous"
            return ParsedDate(date(year, month, day), status)
    except ValueError:
        return ParsedDate(None, "invalid")
    return ParsedDate(None, "invalid")


def clean_email(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    email = text.lower()
    return email if EMAIL_RE.match(email) else None


def only_digits(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    digits = re.sub(r"\D", "", text)
    return digits or None


DOCUMENT_LENGTH = {"PF": 11, "PJ": 14}
_CNPJ_WEIGHTS = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]


def document_check_digits_ok(digits: str) -> bool:
    """Confere os digitos verificadores de um CPF (11) ou CNPJ (14) so com digitos.

    Sequencias repetidas (``111.111.111-11``) sao invalidas por convencao da Receita.
    """
    if not digits.isdigit() or len(set(digits)) == 1:
        return False
    numbers = [int(ch) for ch in digits]
    if len(numbers) == 11:
        for size in (9, 10):
            total = sum(n * (size + 1 - i) for i, n in enumerate(numbers[:size]))
            if (total * 10) % 11 % 10 != numbers[size]:
                return False
        return True
    if len(numbers) == 14:
        for weights in (_CNPJ_WEIGHTS, [6, *_CNPJ_WEIGHTS]):
            size = len(weights)
            remainder = sum(n * w for n, w in zip(numbers[:size], weights, strict=True)) % 11
            if (0 if remainder < 2 else 11 - remainder) != numbers[size]:
                return False
        return True
    return False


def canonical_categories(codes: list[Any], names: list[Any]) -> dict[str, str]:
    """Nome canonico de cada codigo de categoria: a grafia mais frequente.

    Empate: vence a grafia com acentos e depois a ordem alfabetica, o que favorece
    'Eletrônicos' sobre 'eletronicos'. Sem lista fixa: categorias novas funcionam.
    """
    counts: dict[str, Counter] = {}
    for code, name in zip(codes, names, strict=True):
        code_text, name_text = clean_text(code), clean_text(name)
        if code_text is None or name_text is None:
            continue
        counts.setdefault(code_text.upper(), Counter())[name_text] += 1

    def rank(item: tuple[str, int]) -> tuple:
        name, freq = item
        accents = sum(1 for ch in name if not ch.isascii())
        return (-freq, -accents, not name[:1].isupper(), name)

    return {code: sorted(c.items(), key=rank)[0][0] for code, c in counts.items()}
