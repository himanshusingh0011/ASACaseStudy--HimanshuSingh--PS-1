"""Normalisation: the many printed forms of one value compare equal; look-alikes never do."""
import datetime as dt

import pytest

from app.normalize import (compact, description_similarity, mixed_script_words, norm_company,
                           norm_currency, norm_invoice_no, norm_po, parse_amount, parse_date, split_sku)
from app.pdf.pagetext import PageText, Segment


@pytest.mark.parametrize("text,value", [
    ("$1,234.56", 1234.56), ("1.234,56", 1234.56), ("(12.00)", -12.0), ("USD 12", 12.0),
    ("2,851.20", 2851.20), ("1,234", 1234.0), ("12,5", 12.5), ("42.5000", 42.5), ("abc", None),
    (None, None), (7, 7.0)])
def test_parse_amount(text, value):
    assert parse_amount(text) == value


@pytest.mark.parametrize("text,date", [
    ("2026-11-23", dt.date(2026, 11, 23)), ("November 23, 2026", dt.date(2026, 11, 23)),
    ("23 November 2026", dt.date(2026, 11, 23)), ("23-NOV-2026", dt.date(2026, 11, 23)),
    ("11/23/2026", dt.date(2026, 11, 23)), ("Invoicedate:24November2026", dt.date(2026, 11, 24)),
    ("Sept 3, 2026", dt.date(2026, 9, 3))])
def test_parse_date_formats(text, date):
    assert parse_date(text)[0] == date


def test_ambiguous_numeric_date_follows_vendor_locale():
    assert parse_date("03/04/2026") == (dt.date(2026, 3, 4), True)
    assert parse_date("03/04/2026", day_first=True) == (dt.date(2026, 4, 3), True)
    assert parse_date("13/04/2026") == (dt.date(2026, 4, 13), False)


@pytest.mark.parametrize("a,b", [("INV-0042", "42"), ("INV 42", "42"), ("#42", "42"),
                                 ("Invoice No. 42", "42"), ("INV-CW-8812", "CW8812"), ("CW8812", "CW8812"),
                                 ("CW-0042", "CW42"), ("INV-0112", "112")])
def test_invoice_number_normalisation(a, b):
    assert norm_invoice_no(a) == b


def test_inventory_like_numbers_are_not_stripped():
    assert norm_invoice_no("INVENTORY-7") == "INVENTORY7"


def test_po_normalisation():
    assert norm_po("PO-1002") == norm_po("po 1002") == norm_po("1002") == "PO1002"


def test_company_names_compare_without_suffixes_and_lookalikes():
    assert norm_company("Apex Industrial Supply LLC") == norm_company("APEX INDUSTRIAL SUPPLY, L.L.C.")
    assert norm_company("Apex Industriаl Supply LLC") == "apex industrial supply"    # skeleton for MATCHING


def test_mixed_script_detection():
    found = mixed_script_words("Apex Industriаl Supply LLC")
    assert found and found[0]["word"] == "Industriаl" and found[0]["foreign_chars"][0]["unicode"] == "U+0430"
    assert not mixed_script_words("Apex Industrial Supply LLC")
    assert not mixed_script_words("Москва Trading")         # a whole Cyrillic word is not mixing


def test_split_sku():
    assert split_sku("Corrugated box 18 in (CB-18)") == ("Corrugated box 18 in", "CB-18")
    assert split_sku("Fuel surcharge (FUEL)") == ("Fuel surcharge", "FUEL")
    assert split_sku("Ergonomic mesh task chair (black)") == ("Ergonomic mesh task chair (black)", None)


def test_currency():
    assert norm_currency("$") == "USD" and norm_currency("US$") == "USD" and norm_currency("€") == "EUR"


def test_description_similarity_prefers_the_right_po_line():
    inv = "Ergonomic mesh task chair (black)"
    assert description_similarity(inv, "Ergonomic office chair, mesh") > 0.6
    assert description_similarity(inv, "Electric standing desk") == 0


def test_pagetext_returns_the_pages_own_characters():
    pt = PageText([Segment(1, "Apex Industriаl Supply LLC", (0, 0, 100, 10), "text layer")])
    m = pt.find("Apex Industrial Supply LLC")          # model's Latin spelling
    assert m and m.text == "Apex Industriаl Supply LLC" and m.text != "Apex Industrial Supply LLC"


def test_pagetext_number_reading_finds_a_one_digit_misread():
    pt = PageText([Segment(1, "Total due $2,851.20", (0, 0, 100, 10), "ocr")])
    assert pt.number_reading(2861.20, "$2,861.20")[0] == 2851.20
    assert pt.number_reading(2851.20)[0] == 2851.20
    assert pt.number_reading(500.0, "500.00") == (None, None)


def test_compact_ignores_spacing_and_case():
    assert compact("Invoice number: MOS-5560") == compact("Invoicenumber:MOS-5560")
