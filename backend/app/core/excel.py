from collections.abc import Iterable


FORMULA_PREFIXES = ("=", "+", "-", "@")


def safe_excel_text(value: str | None) -> str | None:
    if value and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def safe_excel_value(value: object) -> object:
    return safe_excel_text(value) if isinstance(value, str) else value


def safe_excel_row(values: Iterable[object]) -> list[object]:
    return [safe_excel_value(value) for value in values]
