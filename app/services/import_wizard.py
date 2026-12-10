"""Пошаговый мастер импорта CSV/Excel с сопоставлением колонок."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable

from PySide6.QtWidgets import (
    QWizard, QWizardPage, QVBoxLayout, QLabel, QPushButton, QFileDialog,
    QComboBox, QTableWidget, QTableWidgetItem, QHBoxLayout, QMessageBox,
    QHeaderView, QCheckBox, QProgressBar, QTextEdit,
)
from PySide6.QtCore import Qt

TARGET_FIELDS = [
    ("name", "Название *"),
    ("address", "Адрес *"),
    ("type", "Тип"),
    ("phone", "Телефон"),
    ("latitude", "Широта"),
    ("longitude", "Долгота"),
    ("description", "Описание"),
]


def _read_rows(path: str) -> tuple[list[str], list[dict]]:
    p = Path(path)
    if p.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        headers = [str(h or "").strip() for h in next(it)]
        rows = []
        for row in it:
            d = {}
            for i, h in enumerate(headers):
                if h:
                    d[h] = row[i] if i < len(row) else None
            rows.append(d)
        return headers, rows
    with open(path, encoding="utf-8-sig") as f:
        sample = f.read(2048)
        f.seek(0)
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        reader = csv.DictReader(f, delimiter=delim)
        headers = list(reader.fieldnames or [])
        return headers, list(reader)


class ImportWizard(QWizard):
    def __init__(self, parent, on_import: Callable[[list[dict]], tuple[int, list[str]]]):
        super().__init__(parent)
        self.setWindowTitle("Мастер импорта заведений")
        self.resize(700, 500)
        self._path = ""
        self._headers: list[str] = []
        self._rows: list[dict] = []
        self._mapping: dict[str, str] = {}
        self._on_import = on_import

        self.addPage(self._page_file())
        self.addPage(self._page_map())
        self.addPage(self._page_preview())
        self.addPage(self._page_result())

    def _page_file(self):
        page = QWizardPage()
        page.setTitle("1. Файл")
        page.setSubTitle("Выберите CSV или Excel")
        lay = QVBoxLayout(page)
        self.lbl_file = QLabel("Файл не выбран")
        btn = QPushButton("Выбрать файл…")
        btn.clicked.connect(self._choose)
        lay.addWidget(self.lbl_file)
        lay.addWidget(btn)
        page.registerField("file*", self.lbl_file, "text")
        return page

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Файл", "", "Таблицы (*.csv *.xlsx);;CSV (*.csv);;Excel (*.xlsx)"
        )
        if not path:
            return
        try:
            self._headers, self._rows = _read_rows(path)
            self._path = path
            self.lbl_file.setText(path)
            self._rebuild_map_combos()
            self._fill_preview()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))

    def _page_map(self):
        page = QWizardPage()
        page.setTitle("2. Сопоставление колонок")
        page.setSubTitle("Укажите, какая колонка файла соответствует полю")
        lay = QVBoxLayout(page)
        self._map_combos: dict[str, QComboBox] = {}
        for key, title in TARGET_FIELDS:
            row = QHBoxLayout()
            row.addWidget(QLabel(title))
            cb = QComboBox()
            cb.addItem("— не использовать —", "")
            self._map_combos[key] = cb
            row.addWidget(cb)
            lay.addLayout(row)
        return page

    def _rebuild_map_combos(self):
        for key, cb in self._map_combos.items():
            cb.clear()
            cb.addItem("— не использовать —", "")
            for h in self._headers:
                cb.addItem(h, h)
            # auto-guess
            for h in self._headers:
                hl = h.lower()
                if key == "name" and hl in ("name", "название", "наименование"):
                    cb.setCurrentIndex(cb.findData(h))
                elif key == "address" and hl in ("address", "адрес"):
                    cb.setCurrentIndex(cb.findData(h))
                elif key == "type" and hl in ("type", "тип"):
                    cb.setCurrentIndex(cb.findData(h))
                elif key == "phone" and hl in ("phone", "телефон"):
                    cb.setCurrentIndex(cb.findData(h))

    def _page_preview(self):
        page = QWizardPage()
        page.setTitle("3. Предпросмотр")
        page.setSubTitle("Первые строки после сопоставления")
        lay = QVBoxLayout(page)
        self.preview = QTableWidget()
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.preview)
        return page

    def _fill_preview(self):
        mapping = {k: cb.currentData() for k, cb in self._map_combos.items()}
        cols = [k for k, src in mapping.items() if src]
        self.preview.setColumnCount(len(cols))
        self.preview.setHorizontalHeaderLabels(cols)
        self.preview.setRowCount(0)
        for row in self._rows[:15]:
            r = self.preview.rowCount()
            self.preview.insertRow(r)
            for c, key in enumerate(cols):
                src = mapping[key]
                val = str(row.get(src, "") or "")
                self.preview.setItem(r, c, QTableWidgetItem(val))
        self.preview.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

    def validateCurrentPage(self) -> bool:
        if self.currentId() == 0:
            if not self._path:
                QMessageBox.warning(self, "Файл", "Выберите файл")
                return False
            return True
        if self.currentId() == 1:
            mapping = {k: cb.currentData() for k, cb in self._map_combos.items()}
            if not mapping.get("name") or not mapping.get("address"):
                QMessageBox.warning(self, "Сопоставление", "Нужны колонки Название и Адрес")
                return False
            self._mapping = mapping
            self._fill_preview()
            return True
        if self.currentId() == 2:
            # run import
            mapped_rows = []
            for row in self._rows:
                item = {}
                for key, src in self._mapping.items():
                    if not src:
                        continue
                    item[key] = row.get(src)
                if item.get("name") and item.get("address"):
                    mapped_rows.append(item)
            created, errors = self._on_import(mapped_rows)
            self._result_text.setPlainText(
                f"Импортировано: {created}\nОшибок: {len(errors)}\n\n" + "\n".join(errors[:30])
            )
            return True
        return True

    def _page_result(self):
        page = QWizardPage()
        page.setTitle("4. Результат")
        lay = QVBoxLayout(page)
        self._result_text = QTextEdit()
        self._result_text.setReadOnly(True)
        lay.addWidget(self._result_text)
        return page
