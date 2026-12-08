from datetime import date

import pytest

from pipeline import cleaning


@pytest.mark.parametrize(
    ("raw", "order", "expected", "status"),
    [
        ("2024-03-15", "MDY", date(2024, 3, 15), "ok"),
        ("15-04-2023", "MDY", date(2023, 4, 15), "ok"),  # DD-MM-AAAA
        ("15/04/2023", "MDY", date(2023, 4, 15), "ok"),  # primeiro lado > 12: dd/mm
        ("04/15/2023", "DMY", date(2023, 4, 15), "ok"),  # segundo lado > 12: mm/dd
        ("03/04/2024", "MDY", date(2024, 3, 4), "ambiguous"),
        ("03/04/2024", "DMY", date(2024, 4, 3), "ambiguous"),
        ("05/05/2024", "MDY", date(2024, 5, 5), "ok"),  # iguais: nao ha ambiguidade
        ("2024-02-30", "MDY", None, "invalid"),
        ("ontem", "MDY", None, "invalid"),
        ("NULL", "MDY", None, "null"),
        (None, "MDY", None, "null"),
    ],
)
def test_parse_date_handles_the_erp_formats(raw, order, expected, status):
    parsed = cleaning.parse_date(raw, slash_order=order)
    assert parsed.value == expected
    assert parsed.status == status


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("pix", ("PIX", True)),
        ("Cartao Credito", ("CARTAO_CREDITO", True)),
        ("CARTÃO_DÉBITO", ("CARTAO_DEBITO", True)),
        ("BOLETO", ("BOLETO", True)),
        ("cripto", ("CRIPTO", False)),
        (None, (None, True)),
    ],
)
def test_normalize_payment_methods(raw, expected):
    assert cleaning.normalize_domain(raw, cleaning.FORMAS_PAGAMENTO) == expected


@pytest.mark.parametrize("raw", ["website", "app_mobile", "App Mobile", "APP_MOBIL"])
def test_normalize_channels(raw):
    value, known = cleaning.normalize_domain(raw, cleaning.CANAIS)
    assert known
    assert value in {"WEBSITE", "APP_MOBILE"}


def test_null_texts_become_real_nulls():
    assert cleaning.clean_text(" NULL ") is None
    assert cleaning.clean_text("") is None
    assert cleaning.clean_text(float("nan")) is None
    assert cleaning.clean_text("  Maria ") == "Maria"


def test_email_and_document_cleaning():
    assert cleaning.clean_email(" Maria.Silva@Email.com ") == "maria.silva@email.com"
    assert cleaning.clean_email("NULL") is None
    assert cleaning.clean_email("sem-arroba") is None
    assert cleaning.only_digits("12.345.678/0001-90") == "12345678000190"
    assert cleaning.only_digits("NULL") is None


def test_canonical_category_is_the_most_frequent_spelling():
    codes = ["ELET", "ELET", "ELET", "ELET", "CASA", "CASA", "CASA"]
    names = [
        "Eletrônicos",
        "eletronicos",
        "ELETRÔNICOS",
        "Eletrônicos",
        "Casa e Decoracao",
        "Casa e Decoração",
        "casa e decoração",
    ]
    assert cleaning.canonical_categories(codes, names) == {
        "ELET": "Eletrônicos",
        "CASA": "Casa e Decoração",  # empate: vence a grafia acentuada e capitalizada
    }


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        ("52998224725", True),  # CPF valido
        ("52998224724", False),  # DV errado
        ("00011122233", False),  # sequencia do OLTP sintetico (EDA-011)
        ("11111111111", False),  # repetido
        ("11222333000181", True),  # CNPJ valido
        ("11222333000180", False),
        ("123", False),
    ],
)
def test_document_check_digits(digits, expected):
    assert cleaning.document_check_digits_ok(digits) is expected
