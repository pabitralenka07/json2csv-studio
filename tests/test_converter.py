"""Unit tests for pure JSON/CSV conversion functions in app.converter."""

from __future__ import annotations

import json

import pytest

from app.converter import (
    ConversionError,
    convert_csv_to_json,
    convert_json_to_csv,
    csv_to_json,
    json_to_csv,
)


def test_array_of_flat_objects() -> None:
    src = '[{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}]'
    assert json_to_csv(src) == "id,name\r\n1,Ada\r\n2,Grace\r\n"


def test_single_object_becomes_one_row() -> None:
    src = '{"id": 42, "active": true}'
    assert json_to_csv(src) == "id,active\r\n42,true\r\n"


def test_differing_keys_union_header_and_blank_cells() -> None:
    src = '[{"a": 1, "b": 2}, {"b": 3, "c": 4}, {"a": 5, "d": 6}]'
    assert json_to_csv(src) == "a,b,c,d\r\n1,2,,\r\n,3,4,\r\n5,,,6\r\n"


def test_scalar_value_formatting_preserves_numbers_and_types() -> None:
    src = (
        '[{"int": 1, "float": 1.0, "big": 900719925474099312345, '
        '"neg": -5, "t": true, "f": false, "n": null, "lead": "007"}]'
    )
    expected = "int,float,big,neg,t,f,n,lead\r\n1,1.0,900719925474099312345,-5,true,false,,007\r\n"
    assert json_to_csv(src) == expected


def test_commas_quotes_newlines_unicode_and_emoji() -> None:
    src = json.dumps(
        [
            {
                "greeting,name": 'Hello, "World"',
                'quote"key': "Line1\nLine2",
                "emoji": "Café 🚀",
            }
        ],
        ensure_ascii=False,
    )
    csv_out = json_to_csv(src)
    assert '"greeting,name","quote""key",emoji' in csv_out
    assert '"Hello, ""World""","Line1\nLine2",Café 🚀' in csv_out
    # Confirm clean round trip via csv_to_json.
    parsed = json.loads(csv_to_json(csv_out))
    assert parsed == [
        {
            "greeting,name": 'Hello, "World"',
            'quote"key': "Line1\nLine2",
            "emoji": "Café 🚀",
        }
    ]


@pytest.mark.parametrize("raw", ["", "   \n\t  ", None])
def test_empty_or_non_string_json_rejected(raw: object) -> None:
    with pytest.raises(ConversionError, match="JSON input is empty"):
        json_to_csv(raw)  # type: ignore[arg-type]


def test_invalid_json_reports_line_and_column() -> None:
    with pytest.raises(ConversionError, match=r"line 2, column 8"):
        json_to_csv('{\n  "a": }')


def test_non_standard_json_constant_rejected() -> None:
    with pytest.raises(ConversionError, match="NaN"):
        json_to_csv('[{"value": NaN}]')


@pytest.mark.parametrize("raw", ["123", '"hello"', "true", "null"])
def test_top_level_scalar_rejected(raw: str) -> None:
    with pytest.raises(ConversionError, match="Top-level JSON must be an object"):
        json_to_csv(raw)


def test_empty_array_and_empty_object_rejected() -> None:
    with pytest.raises(ConversionError, match="No records to convert"):
        json_to_csv("[]")
    with pytest.raises(ConversionError, match="No records to convert"):
        json_to_csv("{}")


def test_array_with_non_object_reports_first_index() -> None:
    with pytest.raises(ConversionError, match="Record 1 is not an object"):
        json_to_csv('[{"a": 1}, 42, "str"]')


def test_nested_object_and_nested_array_rejected() -> None:
    with pytest.raises(
        ConversionError,
        match=r'Record 1, key "address": nested objects and arrays are not supported',
    ):
        json_to_csv('[{"name": "Ada"}, {"name": "Grace", "address": {"city": "NYC"}}]')

    with pytest.raises(
        ConversionError,
        match=r'Record 0, key "tags": nested objects and arrays are not supported',
    ):
        json_to_csv('[{"tags": ["a", "b"]}]')


def test_duplicate_keys_rejected() -> None:
    with pytest.raises(ConversionError, match='Duplicate key "id"'):
        json_to_csv('[{"id": 1, "id": 2}]')


def test_formula_protection_on_and_off() -> None:
    src = (
        '[{"eq": "=1+1", "plus": "+SUM(A1)", "minus_str": "-5", '
        '"at": "@cmd", "tab": "\\tcmd", "cr": "\\rcmd", "num": -5, "ok": "safe"}]'
    )
    unprotected = json_to_csv(src, protect_formulas=False)
    assert (
        unprotected
        == 'eq,plus,minus_str,at,tab,cr,num,ok\r\n=1+1,+SUM(A1),-5,@cmd,\tcmd,"\rcmd",-5,safe\r\n'
    )

    protected = json_to_csv(src, protect_formulas=True)
    assert "'=1+1,'+SUM(A1),'-5,'@cmd,'\tcmd,\"'\rcmd\",-5,safe" in protected


def test_json_size_record_and_column_limits() -> None:
    with pytest.raises(ConversionError, match="size limit"):
        convert_json_to_csv('[{"a": "123456"}]', max_bytes=5)

    with pytest.raises(ConversionError, match="maximum of 2 records"):
        convert_json_to_csv('[{"a": 1}, {"a": 2}, {"a": 3}]', max_records=2)

    with pytest.raises(ConversionError, match="maximum of 2 columns"):
        convert_json_to_csv('[{"a": 1, "b": 2, "c": 3}]', max_columns=2)


def test_large_batch_10000_records() -> None:
    records = [{"id": i, "name": f"User {i}", "active": i % 2 == 0} for i in range(10_000)]
    result = convert_json_to_csv(json.dumps(records))
    assert result.rows == 10_000
    assert result.columns == 3


def test_csv_to_json_round_trip_and_type_inference() -> None:
    original = [
        {"id": 1, "score": 9.5, "active": True, "deleted": False, "note": None, "code": "007"}
    ]
    csv_text = json_to_csv(json.dumps(original))

    # Without inference, everything comes back as strings.
    as_strings = json.loads(csv_to_json(csv_text, infer_types=False))
    assert as_strings == [
        {"id": "1", "score": "9.5", "active": "true", "deleted": "false", "note": "", "code": "007"}
    ]

    # With inference, booleans, null, ints, floats convert while "007" stays a string.
    csv_with_null = "id,score,active,deleted,note,code,huge\r\n1,9.5,true,false,null,007,1e500\r\n"
    inferred = json.loads(csv_to_json(csv_with_null, infer_types=True))
    assert inferred == [
        {
            "id": 1,
            "score": 9.5,
            "active": True,
            "deleted": False,
            "note": None,
            "code": "007",
            "huge": "1e500",
        }
    ]


def test_csv_to_json_accepts_bom() -> None:
    csv_text = "\ufeffid,name\r\n1,Ada\r\n"
    assert json.loads(csv_to_json(csv_text, infer_types=True)) == [{"id": 1, "name": "Ada"}]


@pytest.mark.parametrize("raw", ["", "   \r\n", "\ufeff   ", None])
def test_csv_empty_or_non_string_rejected(raw: object) -> None:
    with pytest.raises(ConversionError, match="CSV input is empty"):
        csv_to_json(raw)  # type: ignore[arg-type]


def test_csv_empty_and_duplicate_headers_rejected() -> None:
    with pytest.raises(ConversionError, match="empty column names"):
        csv_to_json("id,,name\r\n1,2,3\r\n")

    with pytest.raises(ConversionError, match='Duplicate CSV header "id"'):
        csv_to_json("id,name,id\r\n1,Ada,2\r\n")


def test_csv_ragged_row_reports_line() -> None:
    with pytest.raises(ConversionError, match="CSV line 3: expected 2 fields, got 3"):
        csv_to_json("id,name\r\n1,Ada\r\n2,Grace,Extra\r\n")


def test_csv_invalid_field_limit_and_row_col_limits() -> None:
    import csv

    previous_limit = csv.field_size_limit(10)
    try:
        with pytest.raises(ConversionError, match="Invalid CSV formatting"):
            csv_to_json("id,name\r\n1,this_value_is_longer_than_ten_bytes\r\n")
    finally:
        csv.field_size_limit(previous_limit)

    with pytest.raises(ConversionError, match="maximum of 1 columns"):
        convert_csv_to_json("a,b\r\n1,2\r\n", max_columns=1)

    with pytest.raises(ConversionError, match="maximum of 1 records"):
        convert_csv_to_json("a\r\n1\r\n2\r\n", max_records=1)
