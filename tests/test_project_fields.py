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


def test_manual_row_and_column_order(project):
    folder, path = project
    book = load_workbook(path)
    sheet = book.active
    sheet.insert_cols(2)
    sheet["B1"] = "Личная заметка"
    sheet["B2"] = "one"
    sheet["B3"] = "two"
    sheet["B3"].number_format = "0.000"
    sheet.move_range("A2:AS2", rows=2)
    sheet.move_range("A3:AS3", rows=-1)
    sheet.move_range("A4:AS4", rows=-1)
    book.create_sheet("Manual")["A1"] = "untouched"
    book.save(path)
    (folder / "xml/archive/current_old.xml").write_text(feed("123"), encoding="utf8")
    (folder / "xml/current.xml").write_text(feed("15423"), encoding="utf8")
    result = service.update_project(folder.parent, folder.name, download=False)
    assert result["added_ids"] == ["5", "4"]
    assert result["restored_excel_ids"] == ["3"]
    assert result["updated_apartments"] == result["repaired_excel_cells"] == 0
    book = load_workbook(path)
    sheet = book.active
    assert [c.value for c in sheet["A"][1:]] == ["2", "1", "5", "4", "3"]
    assert [c.value for c in sheet[1]] == [HEADERS[0], "Личная заметка", *HEADERS[1:]]
    assert (sheet["B2"].value, sheet["B3"].value) == ("two", "one")
    assert sheet["B2"].number_format == "0.000"
    assert book["Manual"]["A1"].value == "untouched"


def test_profile_preserves_manual_cells_and_counts_only_damage(project):
    folder, path = project
    settings = read_settings(folder)
    settings["update_fields"].update({"Изображения": False, "Этаж": False})
    write_settings(folder, settings)
    book = load_workbook(path)
    sheet = book.active
    sheet["S2"], sheet["T2"] = "second", "first"
    sheet["L2"] = "007"
    sheet["G2"] = "мой адрес"
    sheet["B2"] = "wrong"
    sheet["AS1"], sheet["AS2"] = "Личная заметка", "=2+2"
    sheet["J3"] = 42
    book.save(path)
    (folder / "xml/archive/current_old.xml").write_text(feed("12"), encoding="utf8")
    current = feed("12").replace(">100<", ">200<", 1).replace(
        "</offer>", "<image>new</image><floor>5</floor><description>new</description></offer>")
    (folder / "xml/current.xml").write_text(current, encoding="utf8")
    result = service.update_project(folder.parent, folder.name, download=False)
    sheet = load_workbook(path).active
    assert (sheet["S2"].value, sheet["T2"].value) == ("second", "first")
    assert sheet["L2"].value == "007"
    assert sheet["G2"].value == "мой адрес"
    assert sheet["AS2"].value == "=2+2"
    assert sheet["B2"].value == FIELDS["project_name"]
    assert sheet["J2"].value == 200 and sheet["O2"].value == "new"
    assert result["prices_changed"] == 1
    assert result["updated_apartments"] == 2
    assert result["updated_cells"] == 6  # two prices, two descriptions, two plans
    assert result["repaired_excel_cells_by_apartment"] == {"2": 1}


def test_image_like_custom_header(project):
    folder, path = project
    book = load_workbook(path)
    book.active["AS1"] = "Изображение вручную"
    book.active["AS2"] = "manual.png"
    book.save(path)
    service.update_project(folder.parent, folder.name, download=False)
    assert load_workbook(path).active["AS2"].value == "manual.png"


@pytest.mark.parametrize("failure", ["partial_excel", "excel_replace", "json_replace", "rollback_copy"])
def test_failed_settings_transaction(project, monkeypatch, failure):
    folder, path = project
    book = load_workbook(path)
    book.active["AS1"], book.active["AS2"] = "Custom", "manual"
    book.save(path)
    original = path.read_bytes()
    config = folder / "settings.json"
    previous = config.read_bytes()
    replace = Path.replace
    copy = service.shutil.copy2

    def fail_replace(source, target):
        if target == (path if failure == "excel_replace" else config):
            raise PermissionError("locked")
        return replace(source, target)

    def partial_save(self, target):
        Path(target).write_bytes(b"partial")
        raise OSError("disk full")

    def fail_direct_restore(source, target, *args, **kwargs):
        if target == path:
            path.write_bytes(b"partial")
            raise OSError("disk full")
        return copy(source, target, *args, **kwargs)

    monkeypatch.setattr(Path, "replace", fail_replace)
    if failure == "partial_excel":
        monkeypatch.setattr(Workbook, "save", partial_save)
    if failure == "rollback_copy":
        monkeypatch.setattr(service.shutil, "copy2", fail_direct_restore)
    with pytest.raises(OSError):
        service.save_project_fields(folder, {"deal_type": "ДКП"})
    assert config.read_bytes() == previous
    assert path.read_bytes() == original
    assert next((folder / "backups").glob("*.xlsx")).read_bytes() == original
    assert list(path.parent.iterdir()) == [path]


def test_locked_rollback_reports_recovery_path(project, monkeypatch):
    folder, path = project
    original = path.read_bytes()
    replace = Path.replace
    installed = False

    def locked(source, target):
        nonlocal installed
        if installed:
            raise PermissionError("locked")
        if target == path:
            installed = True
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", locked)
    with pytest.raises(RuntimeError) as error:
        service.save_project_fields(folder, {"deal_type": "ДКП"})
    backup = next((folder / "backups").glob("*.xlsx"))
    assert str(backup) in str(error.value)
    assert backup.read_bytes() == original
    assert load_workbook(path).active["AP2"].value == "ДКП"
    assert read_settings(folder)["deal_type"] == "ДДУ"
