from pathlib import Path
from urllib.parse import quote

import pytest
from openpyxl import Workbook, load_workbook

from core import project_service as service
from core.feed_parser import parse_universal
from core.project_fields import declaration_url, excel_filename, validate_fields
from core.settings import read_settings, write_settings

PATH = "/сервисы/каталог-новостроек/объект/12345"
URL = "https://наш.дом.рф" + PATH
CANONICAL = "https://xn--80az8a.xn--d1aqf.xn--p1ai" + quote(PATH)
FIELDS = dict(project_name="ДНС Сити 2", completion_stage="не сдан", heating_type="центральное",
              project_declaration_url=URL, deal_type="ДДУ")
HEADERS = [
    "ID квартиры", "Название ЖК", "Корпус", "Номер квартиры", "Наименование застройщика",
    "Телефон", "Адрес", "Количество комнат", "Отделка", "Цена", "Цена со скидкой",
    "Этаж", "Этажность дома", "Общая площадь", "Описание", "Проектная декларация",
    "Главное изображение", "Планировка", *(f"Изображение {n}" for n in range(1, 23)),
    "Отопление", "Тип сделки ", "Ипотека", "Этап",
]


def feed(ids):
    offers = "".join(f'<offer internal-id="{i}"><building-name>Wrong</building-name>'
                     f'<apartments>00{i}</apartments><price><value>100</value></price></offer>'
                     for i in ids)
    return f'<realty-feed xmlns="urn:test">{offers}</realty-feed>'


def test_filename_and_url():
    assert excel_filename('ЖК: «Юг» / 2?') == 'ЖК_ «Юг» _ 2_ lots.xlsx'
    for value in (URL, CANONICAL, URL + "/?id=55555#other"):
        assert declaration_url(value) == CANONICAL


@pytest.mark.parametrize("value", [URL + "6", URL[:-1], URL[:-5] + "?id=12345",
                                   URL.replace("наш", "чужой"), URL.replace("объект", "банк")])
def test_bad_url(value):
    with pytest.raises(ValueError):
        declaration_url(value)


@pytest.mark.parametrize("key", FIELDS)
def test_required(key):
    with pytest.raises(ValueError):
        validate_fields({**FIELDS, key: "invalid"})


def test_numbers(caplog):
    xml = """<complexes><complex><buildings><building><flats><flat><flat_id>88</flat_id>
      <apartment>001Б</apartment></flat></flats></building></buildings></complex></complexes>"""
    assert parse_universal(xml.encode())[0][0]["Номер квартиры"] == "001Б"
    xml = '<feed><offer internal-id="42"><rooms>3</rooms><floor>7</floor></offer></feed>'
    assert parse_universal(xml.encode())[0][0]["Номер квартиры"] == ""
    assert "42" in caplog.text


@pytest.fixture
def project(tmp_path):
    source = tmp_path / "source.xml"
    source.write_text(feed("12"), encoding="utf8")
    result = service.create_project(tmp_path / "projects", FIELDS["project_name"], str(source),
                                    project_fields=FIELDS)
    return Path(result["project_dir"]), Path(result["excel_path"])


def test_lifecycle(project, monkeypatch):
    folder, path = project
    assert path.name == read_settings(folder)["main_excel"] == "ДНС Сити 2 lots.xlsx"
    book = load_workbook(path)
    sheet = book.active
    assert [c.value for c in sheet[1]] == HEADERS
    assert sheet["D2"].value == "001"
    assert sheet["B2"].value == FIELDS["project_name"]
    assert sheet["P2"].value == CANONICAL
    assert [c.value for c in sheet[2][-4:]] == [
        "центральное", "ДДУ", "Базовая, ДВ, Семейная, IT, Военная\n", "не сдан"]
    sheet["AS1"] = "Custom"
    sheet["AS2"] = "=1+1"
    sheet["AS2"].number_format = "0.00"
    book.create_sheet("Notes")["A1"] = "keep"
    book.save(path)
    monkeypatch.setattr(service, "download_feed", lambda *args: pytest.fail("download"))
    service.save_project_fields(folder, dict(completion_stage="сдан", deal_type="ДКП",
                                             project_declaration_url=URL[:-1] + "6"))
    book = load_workbook(path)
    assert book.active["AR2"].value == "сдан"
    assert book.active["AP2"].value == "ДКП"
    assert next((folder / "backups").glob("*.xlsx"))
    book.active.delete_rows(3)
    book.save(path)
    (folder / "xml/current.xml").write_text(feed("123"), encoding="utf8")
    for _ in range(2):
        result = service.update_project(folder.parent, folder.name, download=False)
        assert result["repaired_excel_cells"] == 0
    book = load_workbook(path)
    assert book["Notes"]["A1"].value == "keep"
    assert book.active["AS2"].value == "=1+1"
    assert book.active["AS2"].number_format == "0.00"
    assert book.active.max_row == 4
    for row in list(book.active.values)[1:]:
        assert row[1] == FIELDS["project_name"]
        assert row[15] == CANONICAL[:-1] + "6"
        assert row[40:44] == ("центральное", "ДКП", "Базовая, ДВ, Семейная, IT, Военная\n", "сдан")


@pytest.mark.parametrize("failure", ["book", "settings"])
def test_failed_save(project, monkeypatch, failure):
    folder, path = project
    original = path.read_bytes()
    settings = read_settings(folder)

    def fail(*args):
        raise PermissionError("locked")

    if failure == "book":
        monkeypatch.setattr(Workbook, "save", fail)
    else:
        monkeypatch.setattr(service, "write_settings", fail)
    with pytest.raises(PermissionError):
        service.save_project_fields(folder, {"deal_type": "Уступка"})
    assert next((folder / "backups").glob("*.xlsx")).read_bytes() == original
    assert original == path.read_bytes()
    assert settings == read_settings(folder)


def test_legacy(project):
    folder, path = project
    settings = read_settings(folder)
    del settings["heating_type"]
    settings["main_excel"] = "lots.xlsx"
    old = path.with_name("lots.xlsx")
    path.rename(old)
    write_settings(folder, settings)
    with pytest.raises(ValueError, match="Настройки проекта"):
        service.update_project(folder.parent, folder.name)
    service.save_project_fields(folder, FIELDS)
    assert read_settings(folder)["main_excel"] == old.name
    assert old.exists()


def test_profile_and_apartment_number_change(project):
    folder, path = project
    settings = read_settings(folder)
    settings["update_fields"]["Цена"] = False
    write_settings(folder, settings)
    xml = feed("12").replace("001", "002А").replace(">100<", ">150<")
    (folder / "xml/current.xml").write_text(xml, encoding="utf8")
    service.update_project(folder.parent, folder.name, download=False)
    sheet = load_workbook(path).active
    assert sheet["D2"].value == "002А"
    assert sheet["J2"].value == 100


def test_new_and_restored_rows(project):
    from core.excel_table import update_excel_from_feed_rows

    folder, path = project
    previous = parse_universal(feed("12").encode())[0]
    rows, columns, _ = parse_universal(feed("123").encode())
    book = load_workbook(path)
    book.active.delete_rows(3)
    book.save(path)
    result = update_excel_from_feed_rows(rows, columns, path, path,
                                         previous_feed_rows=previous, settings=read_settings(folder))
    assert result["added_ids"] == ["3"]
    assert result["restored_excel_ids"] == ["2"]
    sheet = load_workbook(path).active
    for i in [3, 4]:
        assert sheet[f"B{i}"].value == FIELDS["project_name"]
        assert sheet[f"AQ{i}"].value == sheet["AQ2"].value
        assert sheet[f"AR{i}"].value == FIELDS["completion_stage"]
