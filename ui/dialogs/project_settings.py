"""Shared controls for creating and completing project settings."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from core.project_fields import CHOICES, declaration_url, valid_name, validate_fields
from core.project_service import save_project_fields
from core.settings import read_settings


class ProjectFields(QWidget):
    changed = Signal()

    def __init__(self, data=None):
        super().__init__()
        data = data or {}
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setContentsMargins(0, 0, 0, 0)
        self.url = QLineEdit(data.get("project_declaration_url") or "")
        self.url.setPlaceholderText("https://наш.дом.рф/…")
        form.addRow("Ссылка на проектную декларацию *", self.url)
        self.preview = QLineEdit()
        self.preview.setReadOnly(True)
        form.addRow("Нормализованная ссылка", self.preview)
        self.url.textChanged.connect(self.show_link)
        self.show_link()
        self.boxes = {}
        for key, (label, options) in CHOICES.items():
            box = QComboBox()
            box.addItems(options)
            box.setPlaceholderText("Выберите…")
            box.setCurrentIndex(box.findText(data.get(key) or ""))
            box.setEnabled(key != "heating_type" or box.currentIndex() < 0)
            box.currentIndexChanged.connect(lambda _: self.changed.emit())
            form.addRow(label.strip() + " *", box)
            self.boxes[key] = box
        self.error = QLabel()
        self.error.setWordWrap(True)
        form.addRow(self.error)

    def show_link(self):
        try:
            link = declaration_url(self.url.text())
        except ValueError:
            link = ""
        self.preview.setText(link)
        self.preview.setToolTip(link)
        self.changed.emit()

    def values(self, name):
        return validate_fields({
            "project_name": name,
            "project_declaration_url": self.url.text(),
            **{key: box.currentText() for key, box in self.boxes.items()},
        })


class ProjectSettingsDialog(QDialog):
    def __init__(self, directory, parent=None):
        super().__init__(parent)
        self.directory = directory
        data = read_settings(directory)
        self.setWindowTitle("Настройки проекта")
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Название ЖК"))
        self.name = QLineEdit(data["project_name"])
        self.name.setReadOnly(valid_name(self.name.text()))
        layout.addWidget(self.name)
        self.fields = ProjectFields(data)
        layout.addWidget(self.fields)
        buttons = QHBoxLayout()
        buttons.addStretch()
        for title, action in (("Сохранить", self.save), ("Отмена", self.reject)):
            button = QPushButton(title)
            button.clicked.connect(action)
            buttons.addWidget(button)
        layout.addLayout(buttons)

    def save(self):
        try:
            save_project_fields(self.directory, self.fields.values(self.name.text()))
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка сохранения настроек", str(exc))
            return
        self.accept()
