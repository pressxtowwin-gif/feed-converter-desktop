"""Shared validation and reference workbook fields."""
import re
from urllib.parse import quote, unquote, urlsplit

from .feed_parser import COLUMNS_BASE

MORTGAGE = "Базовая, ДВ, Семейная, IT, Военная\n"
DEAL = "Тип сделки "  # The reference header includes a final space.
COLUMNS = [*COLUMNS_BASE, *(f"Изображение {n}" for n in range(1, 23)),
           "Отопление", DEAL, "Ипотека", "Этап"]
CHOICES = {
    "completion_stage": ("Этап", ("сдан", "не сдан")),
    "heating_type": ("Отопление", ("Электрическое", "центральное")),
    "deal_type": (DEAL, ("ДДУ", "ДКП", "Уступка")),
}
DOMAIN = "xn--80az8a.xn--d1aqf.xn--p1ai"
OBJECT_PATH = "/сервисы/каталог-новостроек/объект/"


def excel_filename(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name.strip()) + " lots.xlsx"


def declaration_url(value):
    try:
        url = urlsplit(value.strip())
        path = unquote(url.path).rstrip("/")
        if (url.scheme in ("https", "http")
                and url.netloc.lower() in ("наш.дом.рф", DOMAIN)
                and re.fullmatch(OBJECT_PATH + "[0-9]{5}", path)):
            return f"https://{DOMAIN}{quote(path)}"
    except ValueError:
        pass
    raise ValueError("Укажите ссылку на объект наш.дом.рф с пятизначным номером в конце пути.")


def valid_name(name):
    return any(c.isalpha() and "\u0400" <= c <= "\u052f" for c in name)


def validate_fields(data):
    name = data.get("project_name", "").strip()
    if not valid_name(name):
        raise ValueError("Название ЖК должно содержать кириллицу.")
    result = {"project_name": name,
              "project_declaration_url": declaration_url(data.get("project_declaration_url") or "")}
    for key, (label, options) in CHOICES.items():
        if data.get(key) not in options:
            raise ValueError(f"Выберите значение поля «{label.strip()}».")
        result[key] = data[key]
    return result


def controlled_values(settings):
    fields = validate_fields(settings)
    return {"Название ЖК": fields["project_name"],
            "Проектная декларация": fields["project_declaration_url"],
            "Ипотека": MORTGAGE,
            **{label: fields[key] for key, (label, _) in CHOICES.items()}}
