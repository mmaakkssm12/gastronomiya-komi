#!/usr/bin/env python3
"""
Гастрономия Коми — настольное приложение (Рекомендуемый уровень)
Python + PySide6 + MySQL (OpenServer)

Запуск:
    python main.py
"""
from __future__ import annotations

import sys
import csv
import logging
import traceback
from datetime import datetime, date
from pathlib import Path
from decimal import Decimal, InvalidOperation

# Файловое логирование приложения
_LOG_DIR = Path(__file__).resolve().parent / "logs"
_LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(_LOG_DIR / "app.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("gastronomiya")

from PySide6.QtCore import QFile, Qt, QTimer, QDate
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QMessageBox, QWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView,
    QFileDialog, QComboBox, QLineEdit, QTextEdit, QSpinBox,
    QDoubleSpinBox, QDateEdit, QCheckBox, QPushButton,
)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings
from app.models import (
    init_db, get_session, User, Role, Establishment, Dish,
    Recipe, Review, MasterClass, AuditLog, ApiCache, SyncQueue,
)
from app.services.auth import authenticate, ensure_default_admin, create_user
from app.services.audit import log_action
from app.services.notify import init_tray, notify
from app.services.notify_log import add as notify_log_add, read_last as notify_log_read
from app.services.import_wizard import ImportWizard
from app.services.filters_store import save_named as save_filter, list_names as list_filters, get as get_filter
from app.services.i18n import t, set_lang, get_lang

def notify_ui(title: str, message: str):
    try:
        notify(title, message)
    except Exception:
        pass
    try:
        notify_log_add(title, message)
    except Exception:
        pass
from app.services.api_2gis import search_places, geo_url
from app.services.api_youtube import search_videos, video_url, first_video_id
from app.services.dish_images import image_for_category, image_for_dish
from app.services.twofa import is_enabled as twofa_enabled, verify as twofa_verify, setup as twofa_setup
from app.services import backup_service
from app.services.cache_service import (
    get_cached, set_cache, invalidate,
    mock_2gis_search, mock_osm_geocode, mock_youtube_search,
)
from sqlalchemy import select, func, or_
from sqlalchemy.orm import joinedload


UI_DIR = settings.UI_DIR

# Индексы страниц QStackedWidget
P_CATALOG = 0
P_CARD = 1
P_CREATE_EST = 2
P_CREATE_DISH = 3
P_CREATE_RECIPE = 4
P_CREATE_MC = 5
P_REVIEW = 6
P_IMPORT = 7
P_EXPORT = 8
P_SYNC = 9
P_USERS = 10
P_AUDIT = 11
P_SETTINGS = 12


def load_ui(path: Path) -> QWidget:
    f = QFile(str(path))
    if not f.open(QFile.ReadOnly):
        raise FileNotFoundError(path)
    w = QUiLoader().load(f)
    f.close()
    if w is None:
        raise RuntimeError(f"Не удалось загрузить {path}")
    return w


def find(root: QWidget, name: str):
    return root.findChild(QWidget, name)


def show_error(parent, title: str, text: str):
    QMessageBox.critical(parent, title, text)


def show_info(parent, title: str, text: str):
    QMessageBox.information(parent, title, text)


def show_confirm(parent, title: str, text: str) -> bool:
    reply = QMessageBox.question(
        parent, title, text,
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    )
    return reply == QMessageBox.Yes


def show_toast(parent, text: str, ms: int = 3500):
    if hasattr(parent, "statusBar") and parent.statusBar():
        parent.statusBar().showMessage(text, ms)
    else:
        print(f"[TOAST] {text}")


def set_text(widget, value: str = ""):
    if widget is None:
        return
    if hasattr(widget, "setText"):
        widget.setText(value or "")
    elif hasattr(widget, "setPlainText"):
        widget.setPlainText(value or "")


def get_text(widget) -> str:
    if widget is None:
        return ""
    try:
        from PySide6.QtWidgets import QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QLabel
        if isinstance(widget, QComboBox):
            return (widget.currentText() or "").strip()
        if isinstance(widget, (QLineEdit,)):
            return (widget.text() or "").strip()
        if isinstance(widget, (QTextEdit, QPlainTextEdit)):
            return (widget.toPlainText() or "").strip()
        if isinstance(widget, QLabel):
            return (widget.text() or "").strip()
    except Exception:
        pass
    if hasattr(widget, "toPlainText"):
        return (widget.toPlainText() or "").strip()
    if hasattr(widget, "currentText"):
        return (widget.currentText() or "").strip()
    if hasattr(widget, "text"):
        return (widget.text() or "").strip()
    return ""

    # QComboBox: currentText важнее text()
    if hasattr(widget, "currentText") and not hasattr(widget, "setPlaceholderText"):
        try:
            return (widget.currentText() or "").strip()
        except Exception:
            pass
    if hasattr(widget, "toPlainText"):
        return (widget.toPlainText() or "").strip()
    if hasattr(widget, "text"):
        try:
            return (widget.text() or "").strip()
        except Exception:
            pass
    return ""


def format_recipe_steps(raw: str) -> str:
    """Привести шаги к виду 1) ... 2) ... каждый с новой строки."""
    if not raw:
        return "Шаги пока не указаны."
    s = raw.strip().replace("\r\n", "\n").replace("\r", "\n")
    # уже построчно
    lines = [ln.strip() for ln in s.split("\n") if ln.strip()]
    if len(lines) >= 2:
        out = []
        for i, ln in enumerate(lines, 1):
            # убрать ведущие 1. 1) №
            import re
            ln2 = re.sub(r"^(\d+[\).\:]\s*|шаг\s*\d+[:.\s]*)", "", ln, flags=re.I).strip()
            out.append(f"{i}. {ln2}" if ln2 else f"{i}. {ln}")
        return "\n".join(out)
    # одна строка: попробовать разбить по 1. 2. 3.
    import re
    parts = re.split(r"(?:(?<=\D)|^)\s*(\d+)[\).\:]\s*", s)
    # split gives ['', '1', 'text', '2', 'text2', ...]
    chunks = []
    i = 0
    while i < len(parts):
        if parts[i].isdigit() and i + 1 < len(parts):
            chunks.append(parts[i + 1].strip(" ;.-"))
            i += 2
        else:
            if parts[i].strip():
                chunks.append(parts[i].strip(" ;.-"))
            i += 1
    chunks = [c for c in chunks if c]
    if len(chunks) >= 2:
        return "\n".join(f"{i}. {c}" for i, c in enumerate(chunks, 1))
    # по предложениям
    sents = [x.strip() for x in re.split(r"(?<=[.!;])\s+", s) if x.strip()]
    if len(sents) >= 2:
        return "\n".join(f"{i}. {c}" for i, c in enumerate(sents, 1))
    return f"1. {s}"


# ─────────────────────────────────────────────────────────────
# Login
# ─────────────────────────────────────────────────────────────
class LoginWindow(QMainWindow):
    def __init__(self, ctrl: "Controller"):
        super().__init__()
        self.ctrl = ctrl
        ui = load_ui(UI_DIR / "login.ui")
        self.setCentralWidget(ui.centralWidget() if hasattr(ui, "centralWidget") else ui)
        self.setWindowTitle("Гастрономия Коми — Вход")
        self.resize(900, 540)

        btn = find(self, "loginBtn")
        if btn:
            btn.clicked.connect(self._login)
        guest = find(self, "guestBtn")
        if guest:
            guest.clicked.connect(self.ctrl.open_main_guest)
        reg = find(self, "registerBtn")
        if reg:
            reg.clicked.connect(self.ctrl.open_register)
        pe = find(self, "passwordEdit")
        if pe is not None:
            pe.returnPressed.connect(self._login)

    def _login(self):
        login = get_text(find(self, "loginEdit")).lower()
        password = get_text(find(self, "passwordEdit"))
        if not login or not password:
            show_error(self, "Ошибка", "Введите логин и пароль")
            return
        try:
            with get_session() as session:
                user = authenticate(session, login, password)
                if user is None:
                    show_error(self, "Ошибка входа",
                               "Неверный логин/пароль или учётная запись заблокирована.")
                    return
                # 2FA для admin (если включена)
                if user.is_admin and twofa_enabled(user.login):
                    from PySide6.QtWidgets import QInputDialog
                    code, ok = QInputDialog.getText(
                        self, "2FA", "Введите код из приложения-аутентификатора:"
                    )
                    if not ok or not twofa_verify(user.login, code):
                        show_error(self, "2FA", "Неверный код двухфакторной аутентификации")
                        return
                self.ctrl.current_user = {
                    "id": user.id,
                    "login": user.login,
                    "full_name": user.full_name or user.login,
                    "role_code": user.role_code,
                    "role_name": user.role.name if user.role else "",
                    "is_admin": user.is_admin,
                    "can_edit": user.can_edit,
                    "is_manager": user.is_manager_or_higher,
                }
                notify_ui("Вход", f"Добро пожаловать, {user.full_name or user.login}")
                self.ctrl.open_main()
        except Exception as e:
            show_error(self, "Ошибка БД",
                       f"Не удалось подключиться к базе.\n\n{e}\n\n"
                       "Проверьте OpenServer и базу komi_gastronomiya.")
            traceback.print_exc()


# ─────────────────────────────────────────────────────────────
# Register
# ─────────────────────────────────────────────────────────────
class RegisterWindow(QMainWindow):
    def __init__(self, ctrl: "Controller"):
        super().__init__()
        self.ctrl = ctrl
        ui = load_ui(UI_DIR / "register.ui")
        self.setCentralWidget(ui.centralWidget() if hasattr(ui, "centralWidget") else ui)
        self.setWindowTitle("Гастрономия Коми — Регистрация")
        self.resize(900, 600)

        reg = find(self, "registerBtn")
        if reg:
            reg.clicked.connect(self._register)
        back = find(self, "backBtn")
        if back:
            back.clicked.connect(self.ctrl.open_login)

    def _register(self):
        login = get_text(find(self, "loginEdit")).lower()
        password = get_text(find(self, "passwordEdit"))
        full_name = get_text(find(self, "nameEdit") or find(self, "fullNameEdit"))
        if len(login) < 3:
            show_error(self, "Ошибка", "Логин не короче 3 символов")
            return
        if len(password) < 6:
            show_error(self, "Ошибка", "Пароль не короче 6 символов")
            return
        try:
            with get_session() as session:
                create_user(session, login=login, password=password,
                            full_name=full_name, role_code="user")
            show_info(self, "Успех", f"Пользователь «{login}» зарегистрирован.")
            self.ctrl.open_login()
        except Exception as e:
            show_error(self, "Ошибка", f"Не удалось зарегистрировать:\n{e}")


# ─────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self, ctrl: "Controller"):
        super().__init__()
        self.ctrl = ctrl
        self.user = ctrl.current_user or {
            "id": None, "login": "guest", "full_name": "Гость",
            "role_code": "guest", "role_name": "Гость",
            "is_admin": False, "can_edit": False, "is_manager": False,
        }
        self._edit_est_id: int | None = None  # id редактируемого заведения
        self._edit_dish_id: int | None = None
        self._selected_est_id: int | None = None
        self._catalog_mode: str = "est"  # est | dishes | recipes | mc | trash | reviews
        self._page_size: int = 25
        self._page_num: int = 0
        self._selected_row_id: int | None = None

        ui = load_ui(UI_DIR / "main_window.ui")
        self.setCentralWidget(ui.centralWidget() if hasattr(ui, "centralWidget") else ui)
        self.setWindowTitle(
            f"Гастрономия Коми — {self.user['full_name']} ({self.user['role_name']})"
        )
        self.resize(1280, 800)
        self.setMinimumSize(1024, 768)

        self.stack = find(self, "stackedWidget")
        self._bind_navigation()
        self._bind_catalog()
        self._bind_est_form()
        self._bind_dish_form()
        self._bind_recipe_form()
        self._bind_mc_form()
        self._bind_review_form()
        self._bind_users()
        self._bind_audit()
        self._bind_import_export()
        self._bind_sync()
        self._bind_settings()
        self._apply_role_restrictions()
        self._update_ctx_labels()
        self._ensure_dishes_for_all_est()
        self._ensure_ctx_buttons()
        self._load_catalog()
        self._set_nav_checked("navCatalog")
        self._apply_role_restrictions()
        self._update_ctx_labels()
        self._configure_search_bar("est")
        self._dark_theme = False
        try:
            pref = (ROOT / "data" / "ui_prefs.txt").read_text(encoding="utf-8").strip().splitlines()[0]
        except Exception:
            pref = "dark"
        if pref == "light":
            self._dark_theme = True
            self._toggle_theme()  # -> light
        else:
            self._apply_dark_theme()
            self._dark_theme = True


        # Горячие клавиши
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._hotkey_save)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        QShortcut(QKeySequence("F5"), self, activated=self._load_catalog)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=lambda: self._goto(P_CREATE_EST))
        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self._show_list("trash"))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self._show_list("reviews"))
        QShortcut(QKeySequence("Ctrl+D"), self, activated=lambda: self._goto(P_CREATE_DISH))
        QShortcut(QKeySequence("Ctrl+M"), self, activated=lambda: self._goto(P_CREATE_MC))
        QShortcut(QKeySequence("Ctrl+Right"), self, activated=self._page_next)
        QShortcut(QKeySequence("Ctrl+Left"), self, activated=self._page_prev)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self._toggle_language)
        QShortcut(QKeySequence("Ctrl+Shift+F"), self, activated=self._save_current_filter)

    # ─── Навигация ───────────────────────────────────────────

    def _set_nav_checked(self, active_name: str):
        """Подсветка только активной кнопки сайдбара."""
        names = [
            "navCatalog", "navDishes", "navRecipes", "navMc",
            "navImport", "navExport", "navSync", "navUsers", "navAudit", "navSettings",
        ]
        for n in names:
            btn = find(self, n)
            if btn and hasattr(btn, "setChecked"):
                btn.setChecked(n == active_name)



    def _ensure_dishes_for_all_est(self):
        """Единые демо-данные для ВСЕХ ролей: города, типы, полные рецепты."""
        from decimal import Decimal
        from datetime import datetime, timedelta

        # Название, адрес, тип, телефон, lat, lon, описание
        ALL_ESTS = [
            ("Этно-кафе «Парма»", "г. Сыктывкар, ул. Коммунистическая, 67", "этно-кафе",
             "+7 (8212) 24-53-03", 61.66880, 50.83620,
             "Коми-кухня в центре Сыктывкара: шанежки, юрка, северная рыба."),
            ("Ресторан «Асъядор»", "г. Сыктывкар, ул. Коммунистическая, 67", "ресторан",
             "+7 (8212) 43-42-39", 61.66890, 50.83640,
             "Ресторан на Коммунистической: европейская и северная кухня."),
            ("Пивной ресторан «MAYBEER»", "г. Сыктывкар, пр-т Октябрьский, 123/7", "ресторан",
             "+7 (8212) 72-87-99", 61.67020, 50.84250,
             "Бар-ресторан на Октябрьском проспекте."),
            ("Кафе «Национальное»", "г. Сыктывкар, ул. Советская, 22", "кафе",
             "+7 (8212) 21-00-00", 61.66750, 50.83580,
             "Национальная кухня на Советской улице."),
            ("Столовая «Вычегда»", "г. Сыктывкар, ул. Первомайская, 62", "столовая",
             "+7 (8212) 24-10-10", 61.66520, 50.82890,
             "Доступные обеды, супы и выпечка Коми."),
            ("Кафе «Lucky Star»", "г. Сыктывкар, пр-т Октябрьский, 141", "кафе",
             "+7 (8212) 46-95-95", 61.67100, 50.84400,
             "Кафе на Октябрьском проспекте."),
            ("Столовая «Воркута»", "г. Воркута, ул. Ленина, 8", "столовая",
             "+7 (82151) 5-11-00", 67.49790, 64.05280,
             "Северные блюда и пельмени в Воркуте."),
            ("Ресторан «Ижма»", "г. Ухта, ул. Мира, 15", "ресторан",
             "+7 (8216) 70-55-66", 63.56720, 53.69350,
             "Рыбные блюда и дичь в Ухте."),
            ("Кафе «Печора»", "г. Ухта, пр-т Ленина, 31", "кафе",
             "+7 (8216) 76-20-20", 63.56250, 53.68800,
             "Уютное кафе в центре Ухты."),
        ]

        # Уникальные блюда (без повторов между заведениями)
        UNIQUE_DISHES = [
            ("Шаньги с картофелем", "выпечка", "Открытые пирожки с картофельной начинкой."),
            ("Шаньги с пшённой кашей", "выпечка", "Традиционные шаньги с пшённой начинкой."),
            ("Калитки с творогом", "выпечка", "Ржаные калитки с творогом."),
            ("Калитки с брусникой", "выпечка", "Сладкие калитки с брусничной начинкой."),
            ("Сочни с сыром", "выпечка", "Печёные сочни с сырной начинкой."),
            ("Ржаной колобок", "выпечка", "Плотный ржаной колобок к супу."),
            ("Юрка (пельмени по-коми)", "основное", "Пельмени с мясом со сметаной."),
            ("Пельмени с олениной", "основное", "Пельмени из северного мяса."),
            ("Стейк из оленины", "основное", "Оленина с брусничным соусом."),
            ("Тушёная оленина с грибами", "основное", "Томлёная оленина с лесными грибами."),
            ("Жареный сиг", "основное", "Сиг на сковороде с луком."),
            ("Ряпушка в сметане", "основное", "Северная рыба в сметанном соусе."),
            ("Гуляш из лосятины", "основное", "Сытный гуляш из лосятины."),
            ("Котлеты из щуки", "основное", "Рыбные котлеты по-северному."),
            ("Уха из сига", "суп", "Наваристая уха из сига."),
            ("Уха из налима", "суп", "Уха с налимом и картофелем."),
            ("Суп с ячневой крупой", "суп", "Северный суп с ячневой крупой."),
            ("Щи с грибами", "суп", "Кислые щи с сушёными грибами."),
            ("Солянка по-коми", "суп", "Мясная солянка с солёными огурцами."),
            ("Гороховый суп с копчёностями", "суп", "Плотный гороховый суп."),
            ("Пирог с черникой", "десерт", "Открытый пирог с лесной черникой."),
            ("Пирог с морошкой", "десерт", "Сладкий пирог с морошкой."),
            ("Брусничный кисель", "десерт", "Кисель из брусники."),
            ("Творожная запеканка", "десерт", "Запеканка со сметаной."),
            ("Блины с вареньем из морошки", "десерт", "Тонкие блины с северным вареньем."),
            ("Морс брусничный", "напиток", "Домашний морс из брусники."),
            ("Морс из клюквы", "напиток", "Кислый клюквенный морс."),
            ("Чай с чабрецом", "напиток", "Травяной чай с чабрецом."),
            ("Сбитень северный", "напиток", "Согревающий сбитень с мёдом."),
            ("Компот из сушёных ягод", "напиток", "Компот из черники и брусники."),
            ("Картофель с диким луком", "основное", "Отварной картофель с зеленью."),
            ("Каша пшённая с маслом", "основное", "Рассыпчатая пшённая каша."),
            ("Оладьи на кефире", "выпечка", "Пышные оладьи."),
            ("Вареники с картошкой", "основное", "Вареники со сметаной."),
            ("Запечённая форель", "основное", "Форель с лимоном и укропом."),
            ("Салат из свёклы с чесноком", "основное", "Простой северный салат."),
            ("Квашеная капуста с клюквой", "основное", "Капуста с ягодами."),
            ("Суп-пюре из тыквы", "суп", "Нежный тыквенный суп."),
            ("Медовые пряники", "десерт", "Пряники на меду."),
            ("Ягодный куш", "десерт", "Десерт из свежих ягод."),
            ("Кефир домашний", "напиток", "Охлаждённый кефир."),
            ("Лимонад брусничный", "напиток", "Газированный напиток с брусникой."),
            ("Пирог с капустой", "выпечка", "Закрытый пирог с капустой."),
            ("Кулебяка с рыбой", "выпечка", "Рыбная кулебяка."),
            ("Бефстроганов из говядины", "основное", "Классический бефстроганов."),
            ("Гречка с грибами", "основное", "Гречневая каша с белыми грибами."),
            ("Борщ сибирский", "суп", "Борщ с мясом и чесноком."),
            ("Окрошка на квасе", "суп", "Холодная окрошка."),
            ("Сырники со сметаной", "десерт", "Творожные сырники."),
            ("Шарлотка яблочная", "десерт", "Пирог с яблоками."),
            ("Морс черничный", "напиток", "Морс из черники."),
            ("Квас домашний", "напиток", "Хлебный квас."),
            ("Лепёшки на сметане", "выпечка", "Мягкие лепёшки."),
            ("Чебуреки с мясом", "выпечка", "Жареные чебуреки."),
            ("Шашлык из свинины", "основное", "Шашлык с маринованным луком."),
            ("Курица в сметане", "основное", "Тушёная курица."),
            ("Рассольник", "суп", "Суп с перловкой и солёными огурцами."),
            ("Лапша куриная", "суп", "Домашняя лапша."),
            ("Медовик", "десерт", "Торт медовик."),
            ("Панкейки", "десерт", "Панкейки с ягодами."),
            ("Чай с лимоном", "напиток", "Чёрный чай с лимоном."),
            ("Какао", "напиток", "Горячее какао."),
            ("Пирог с мясом", "выпечка", "Сытный мясной пирог."),
        ]

        # Полные рецепты: ингредиенты + шаги + сложность + время
        FULL_RECIPES = {
            "Шаньги с картофелем": {
                "diff": "лёгкая", "time": 50,
                "ings": (
                    "• Картофель — 500 г\n"
                    "• Мука пшеничная — 400 г\n"
                    "• Молоко — 200 мл\n"
                    "• Сливочное масло — 80 г\n"
                    "• Яйцо — 1 шт.\n"
                    "• Соль — 1 ч.л.\n"
                    "• Сметана для смазки — 2 ст.л."
                ),
                "steps": (
                    "1. Картофель отварить, размять в пюре, добавить масло, соль и немного молока.\n"
                    "2. Замесить мягкое тесто из муки, молока, яйца и соли, дать отдохнуть 20 минут.\n"
                    "3. Раскатать лепёшки, выложить картофельную начинку, защипать края.\n"
                    "4. Смазать сметаной и выпекать при 200 °C 20–25 минут до румяности.\n"
                    "5. Подавать горячими со сметаной."
                ),
            },
            "Юрка (пельмени по-коми)": {
                "diff": "средняя", "time": 90,
                "ings": (
                    "• Мука — 500 г\n"
                    "• Яйцо — 2 шт.\n"
                    "• Вода — 200 мл\n"
                    "• Фарш (говядина/оленина) — 400 г\n"
                    "• Лук репчатый — 2 шт.\n"
                    "• Соль, перец — по вкусу\n"
                    "• Сметана для подачи"
                ),
                "steps": (
                    "1. Замесить крутое тесто из муки, яиц, воды и соли, накрыть и отложить на 30 минут.\n"
                    "2. Фарш смешать с мелко нарезанным луком, посолить и поперчить.\n"
                    "3. Раскатать тесто, вырезать кружки, выложить фарш и слепить пельмени.\n"
                    "4. Варить в кипящей подсоленной воде 8–10 минут после всплытия.\n"
                    "5. Подавать со сметаной и зеленью."
                ),
            },
            "Уха из сига": {
                "diff": "средняя", "time": 60,
                "ings": (
                    "• Сиг (или другая белая рыба) — 600 г\n"
                    "• Картофель — 3 шт.\n"
                    "• Лук — 1 шт.\n"
                    "• Морковь — 1 шт.\n"
                    "• Лавровый лист — 2 шт.\n"
                    "• Укроп, соль, перец — по вкусу\n"
                    "• Вода — 1,5 л"
                ),
                "steps": (
                    "1. Рыбу выпотрошить, нарезать кусками, голову и хребет использовать для бульона.\n"
                    "2. Сварить бульон 25 минут, процедить.\n"
                    "3. Добавить нарезанный картофель, морковь и лук, варить 15 минут.\n"
                    "4. Положить куски филе, лавровый лист, варить ещё 10 минут.\n"
                    "5. Посолить, поперчить, посыпать укропом и подавать."
                ),
            },
            "Пирог с черникой": {
                "diff": "лёгкая", "time": 55,
                "ings": (
                    "• Мука — 350 г\n"
                    "• Сливочное масло — 120 г\n"
                    "• Сахар — 100 г\n"
                    "• Яйцо — 1 шт.\n"
                    "• Черника свежая или замороженная — 300 г\n"
                    "• Крахмал — 1 ст.л.\n"
                    "• Щепотка соли"
                ),
                "steps": (
                    "1. Масло растереть с сахаром, добавить яйцо и муку, замесить песочное тесто.\n"
                    "2. Большую часть теста выложить в форму, сформировать бортики.\n"
                    "3. Чернику смешать с крахмалом и оставшимся сахаром, выложить на основу.\n"
                    "4. Сверху — решётка из остатков теста.\n"
                    "5. Выпекать при 180 °C 30–35 минут. Остудить и нарезать."
                ),
            },
            "Стейк из оленины": {
                "diff": "сложная", "time": 40,
                "ings": (
                    "• Вырезка оленя — 400 г\n"
                    "• Брусника — 150 г\n"
                    "• Сахар — 1 ст.л.\n"
                    "• Сливочное масло — 30 г\n"
                    "• Соль, перец, розмарин — по вкусу\n"
                    "• Растительное масло для жарки"
                ),
                "steps": (
                    "1. Мясо нарезать стейками толщиной 2 см, посолить, поперчить, дать полежать 15 минут.\n"
                    "2. Разогреть сковороду с маслом, обжарить стейки по 3–4 минуты с каждой стороны.\n"
                    "3. Добавить сливочное масло и розмарин, полить мясо.\n"
                    "4. Бруснику прогреть с сахаром до соуса.\n"
                    "5. Подавать стейк с брусничным соусом."
                ),
            },
            "Морс брусничный": {
                "diff": "лёгкая", "time": 25,
                "ings": (
                    "• Брусника — 300 г\n"
                    "• Вода — 1,5 л\n"
                    "• Сахар — 100–150 г\n"
                    "• Мята — по желанию"
                ),
                "steps": (
                    "1. Бруснику размять толкушкой.\n"
                    "2. Залить горячей водой, довести до кипения и сразу снять с огня.\n"
                    "3. Добавить сахар, размешать.\n"
                    "4. Настоять 15–20 минут, процедить.\n"
                    "5. Охладить и подавать с мятой."
                ),
            },
            "Калитки с творогом": {
                "diff": "средняя", "time": 70,
                "ings": (
                    "• Ржаная мука — 250 г\n"
                    "• Пшеничная мука — 100 г\n"
                    "• Кефир или простокваша — 200 мл\n"
                    "• Творог — 300 г\n"
                    "• Яйцо — 1 шт.\n"
                    "• Сметана — 2 ст.л.\n"
                    "• Соль, сахар — по вкусу"
                ),
                "steps": (
                    "1. Замесить ржаное тесто на кефире, тонко раскатать.\n"
                    "2. Творог смешать с яйцом, сметаной, солью и сахаром.\n"
                    "3. Вырезать кружки, выложить начинку, защипать края «калиточкой».\n"
                    "4. Смазать сметаной.\n"
                    "5. Выпекать при 190 °C около 25 минут."
                ),
            },
            "Суп с ячневой крупой": {
                "diff": "лёгкая", "time": 50,
                "ings": (
                    "• Ячневая крупа — 80 г\n"
                    "• Картофель — 3 шт.\n"
                    "• Морковь — 1 шт.\n"
                    "• Лук — 1 шт.\n"
                    "• Мясной бульон — 1,5 л (или вода)\n"
                    "• Лавровый лист, соль, перец, зелень"
                ),
                "steps": (
                    "1. Крупу промыть, засыпать в кипящий бульон, варить 15 минут.\n"
                    "2. Добавить нарезанный картофель.\n"
                    "3. Лук и морковь обжарить и добавить в суп.\n"
                    "4. Варить до мягкости картофеля, посолить, положить лавровый лист.\n"
                    "5. Посыпать зеленью и подавать."
                ),
            },
        }

        MC_LIST = [
            ("Мастер-класс: шанежки", "dQw4w9WgXcQ"),
            ("Мастер-класс: пельмени", "jNQXAC9IVRw"),
            ("Мастер-класс: уха", "9bZkp7q19f0"),
            ("Мастер-класс: пирог с ягодами", "kJQP7kiw5Fk"),
            ("Мастер-класс: калитки", "3JZ_D3ELwOQ"),
            ("Мастер-класс: морс", "e-ORhEE9VVg"),
            ("Мастер-класс: северный суп", "fJ9rUzIMcZQ"),
        ]

        try:
            with get_session() as session:
                keep_names = {x[0] for x in ALL_ESTS}
                ests_all = list(session.scalars(
                    select(Establishment).where(Establishment.deleted_at.is_(None))
                    .order_by(Establishment.id)
                ).all())

                for i, (name, addr, typ, phone, lat, lon, desc) in enumerate(ALL_ESTS):
                    if i < len(ests_all):
                        e = ests_all[i]
                        e.name = name
                        e.address = addr
                        e.type = typ
                        e.phone = phone
                        e.latitude = Decimal(str(lat))
                        e.longitude = Decimal(str(lon))
                        e.description = desc
                        e.status = "published"
                        e.deleted_at = None
                    else:
                        session.add(Establishment(
                            name=name, address=addr, type=typ, phone=phone,
                            latitude=Decimal(str(lat)), longitude=Decimal(str(lon)),
                            description=desc, status="published",
                        ))
                session.flush()

                # Убрать из активных всё, чего нет в едином списке
                for e in session.scalars(select(Establishment)).all():
                    if e.name not in keep_names and e.deleted_at is None:
                        e.deleted_at = datetime.utcnow()
                    elif e.name in keep_names:
                        e.deleted_at = None

                ests = session.scalars(
                    select(Establishment).where(Establishment.deleted_at.is_(None))
                ).all()

                # Убрать дубликаты имён: оставить одно блюдо на имя, остальные в корзину
                from collections import defaultdict
                by_name = defaultdict(list)
                for d in session.scalars(select(Dish).where(Dish.deleted_at.is_(None))).all():
                    by_name[d.name].append(d)
                for name, items in by_name.items():
                    items.sort(key=lambda x: x.id)
                    for extra in items[1:]:
                        extra.deleted_at = datetime.utcnow()

                # Уникальные блюда: раздаём по заведениям без повторов имён
                used_names = {
                    d.name for d in session.scalars(
                        select(Dish).where(Dish.deleted_at.is_(None))
                    ).all()
                }
                pool = [x for x in UNIQUE_DISHES if x[0] not in used_names]
                # если мало активных — добрать до 7 на каждое заведение из пула
                for est in ests:
                    have_cnt = session.scalar(
                        select(func.count()).select_from(Dish).where(
                            Dish.establishment_id == est.id,
                            Dish.deleted_at.is_(None),
                        )
                    ) or 0
                    need = max(0, 7 - int(have_cnt))
                    for _ in range(need):
                        if not pool:
                            break
                        name, cat, desc = pool.pop(0)
                        session.add(Dish(
                            name=name, category=cat, national_cuisine="коми",
                            description=f"{desc} Заведение: «{est.name}».",
                            is_traditional=True, establishment_id=est.id,
                            status="published",
                        ))
                        used_names.add(name)
                session.flush()

                # Полные рецепты на каждое блюдо (обновить или создать)
                dishes = session.scalars(
                    select(Dish).where(Dish.deleted_at.is_(None))
                ).all()
                for d in dishes:
                    base = d.name
                    # если имя с суффиксом заведения — взять шаблон по началу
                    rec = FULL_RECIPES.get(base)
                    if not rec:
                        for k, v in FULL_RECIPES.items():
                            if base.startswith(k) or k in base:
                                rec = v
                                break
                    if not rec:
                        rec = {
                            "diff": "средняя", "time": 45,
                            "ings": f"• Продукты для «{base}»\n• Соль, перец\n• Зелень",
                            "steps": (
                                f"1. Подготовить продукты для «{base}».\n"
                                f"2. Обработать ингредиенты.\n"
                                f"3. Приготовить по традиции коми-кухни.\n"
                                f"4. Довести до вкуса.\n"
                                f"5. Подать к столу."
                            ),
                        }
                    existing = session.scalars(
                        select(Recipe).where(Recipe.dish_id == d.id, Recipe.deleted_at.is_(None))
                    ).first()
                    if existing:
                        existing.cooking_steps = rec["steps"]
                        existing.ingredients = rec["ings"]
                        existing.difficulty = rec["diff"]
                        existing.cooking_time_min = rec["time"]
                    else:
                        session.add(Recipe(
                            dish_id=d.id,
                            cooking_steps=rec["steps"],
                            ingredients=rec["ings"],
                            difficulty=rec["diff"],
                            cooking_time_min=rec["time"],
                        ))

                # МК
                mc_count = session.scalar(
                    select(func.count()).select_from(MasterClass).where(
                        MasterClass.deleted_at.is_(None)
                    )
                ) or 0
                if mc_count < 7 and ests:
                    existing_mc = {m.name for m in session.scalars(select(MasterClass)).all()}
                    base = datetime.utcnow() + timedelta(days=3)
                    for i, (title, vid) in enumerate(MC_LIST):
                        if title in existing_mc:
                            continue
                        est = ests[i % len(ests)]
                        session.add(MasterClass(
                            name=title,
                            event_datetime=base + timedelta(days=i * 2),
                            host="Шеф-повар «Гастрономия Коми»",
                            duration_minutes=90,
                            status="new",
                            establishment_id=est.id,
                            youtube_url=f"https://www.youtube.com/watch?v={vid}",
                            youtube_video_id=vid,
                        ))

                session.commit()
                logger.info(
                    "Единые данные: заведений=%s, блюд обновлено, рецепты полные",
                    len(ests),
                )
        except Exception as e:
            logger.warning("ensure seed: %s", e)
            traceback.print_exc()

    def _ensure_ctx_buttons(self):
        """Создать доп. кнопки на страницах (один раз)."""
        from PySide6.QtWidgets import QPushButton, QHBoxLayout, QWidget
        # --- Пользователи: кнопка пароля ---
        if find(self, "blockUserBtn") and not find(self, "changePwdBtn"):
            parent = find(self, "blockUserBtn").parent()
            lay = parent.layout() if parent else None
            if lay is not None:
                btn = QPushButton("Сменить пароль")
                btn.setObjectName("changePwdBtn")
                btn.clicked.connect(self._change_user_password)
                # вставить после block
                lay.addWidget(btn)
                btn2 = QPushButton("Обновить список")
                btn2.setObjectName("refreshUsersBtn")
                btn2.clicked.connect(self._load_users)
                lay.addWidget(btn2)

        # верхняя панель каталога убрана по запросу

        # --- Настройки: только нужные кнопки по ролям ---
        if find(self, "clearCacheBtn") and not find(self, "settingsExtraBtn"):
            parent = find(self, "clearCacheBtn").parent()
            lay = parent.layout() if parent else None
            if lay is not None:
                b = QPushButton("Тема: светлая / тёмная")
                b.setObjectName("settingsExtraBtn")
                b.clicked.connect(self._toggle_theme)
                lay.addWidget(b)
                # Backup — один пункт, только manager/admin
                if self.user.get("is_manager") or self.user.get("is_admin"):
                    b2 = QPushButton("Резервное копирование…")
                    b2.setObjectName("settingsBackupBtn")
                    b2.clicked.connect(self._backup_menu)
                    lay.addWidget(b2)
                if self.user.get("is_admin"):
                    b3 = QPushButton("Включить 2FA")
                    b3.setObjectName("settings2faBtn")
                    b3.clicked.connect(self._setup_2fa)
                    lay.addWidget(b3)

        # --- Синхронизация ---
        if find(self, "syncNowBtn") and not find(self, "syncRefreshBtn"):
            parent = find(self, "syncNowBtn").parent()
            lay = parent.layout() if parent else None
            if lay is not None:
                b = QPushButton("Обновить статус")
                b.setObjectName("syncRefreshBtn")
                b.clicked.connect(self._do_sync)
                lay.addWidget(b)

    def _update_ctx_labels(self):
        """Подписи кнопок каталога под текущий режим + права роли."""
        # флаги роли всегда актуальны
        role = (self.user.get("role_code") or "guest").lower()
        self.user["can_edit"] = role in ("operator", "manager", "admin")
        self.user["is_manager"] = role in ("manager", "admin")
        self.user["is_admin"] = role == "admin"
        mode = getattr(self, "_catalog_mode", "est")
        can_edit = bool(self.user.get("can_edit", False))
        is_manager = bool(self.user.get("is_manager", False))
        role = self.user.get("role_code", "user")

        add_btn = find(self, "addEstBtn")
        edit_btn = find(self, "editEstBtn")
        del_btn = find(self, "delEstBtn")
        open_btn = find(self, "openCardBtn")

        # open_btn для блюд не нужен — открытие по двойному клику
        labels = {
            "est": ("+ Добавить", "Редактировать", "Удалить", "Открыть"),
            "dishes": ("+ Блюдо", "Редактировать", "Удалить", "—"),
            "recipes": ("+ Рецепт", "—", "—", "—"),
            "mc": ("+ Мастер-класс", "Сменить статус", "Отменить МК", "Видео"),
            "trash": ("—", "Восстановить", "—", "—"),
            "reviews": ("—", "Одобрить", "Отклонить", "—"),
        }
        a, e, d, o = labels.get(mode, labels["est"])

        if add_btn:
            add_btn.setText(a)
            add_btn.setVisible(a != "—" and can_edit)

        if edit_btn:
            edit_btn.setText(e)
            if mode == "reviews":
                edit_btn.setVisible(e != "—" and is_manager)
            elif mode == "trash":
                edit_btn.setVisible(e != "—" and can_edit)
            else:
                edit_btn.setVisible(e != "—" and can_edit)

        if del_btn:
            del_btn.setText(d)
            if mode == "reviews":
                del_btn.setVisible(d != "—" and is_manager)
            else:
                del_btn.setVisible(d != "—" and can_edit)

        if open_btn:
            open_btn.setText(o if o != "—" else "Открыть")
            # блюда/рецепты — без отдельной кнопки карточки
            if mode in ("dishes", "recipes"):
                open_btn.setVisible(False)
            else:
                open_btn.setVisible(o != "—")



    def _bind_navigation(self):
        # Кнопка «Заведения» сбрасывает режим
        if find(self, "navCatalog"):
            find(self, "navCatalog").clicked.connect(
                lambda: (setattr(self, "_catalog_mode", "est"),
                         self._set_nav_checked("navCatalog"),
                         self._goto(P_CATALOG))
            )
        if find(self, "btnCatalog"):
            find(self, "btnCatalog").clicked.connect(
                lambda: (setattr(self, "_catalog_mode", "est"),
                         self._set_nav_checked("navCatalog"),
                         self._goto(P_CATALOG))
            )

        mapping = {
            "navImport": P_IMPORT, "navExport": P_EXPORT,
            "navSync": P_SYNC, "navUsers": P_USERS,
            "navAudit": P_AUDIT, "navSettings": P_SETTINGS,
            "btnCatalog": P_CATALOG, "btnEstablishments": P_CATALOG,
            "btnCard": P_CARD,
            "btnNewEst": P_CREATE_EST, "btnNewDish": P_CREATE_DISH,
            "btnNewRecipe": P_CREATE_RECIPE, "btnNewMC": P_CREATE_MC,
            "btnReview": P_REVIEW, "btnImport": P_IMPORT,
            "btnExport": P_EXPORT, "btnSync": P_SYNC,
            "btnUsers": P_USERS, "btnAudit": P_AUDIT,
            "btnSettings": P_SETTINGS,
        }
        for name, page in mapping.items():
            btn = find(self, name)
            if btn:
                btn.clicked.connect(
                    lambda checked=False, p=page, n=name: (
                        self._set_nav_checked(n if n.startswith("nav") else {
                            "btnImport": "navImport", "btnExport": "navExport",
                            "btnSync": "navSync", "btnUsers": "navUsers",
                            "btnAudit": "navAudit", "btnSettings": "navSettings",
                        }.get(n, n)),
                        self._goto(p),
                    )
                )

        # Списки сущностей в таблице каталога (просмотр для всех ролей)
        if find(self, "navDishes"):
            find(self, "navDishes").clicked.connect(
                lambda checked=False: (self._set_nav_checked("navDishes"), self._show_list("dishes"))
            )
        if find(self, "navRecipes"):
            find(self, "navRecipes").clicked.connect(
                lambda checked=False: (self._set_nav_checked("navRecipes"), self._show_list("recipes"))
            )
        if find(self, "navMc"):
            find(self, "navMc").clicked.connect(
                lambda checked=False: (self._set_nav_checked("navMc"), self._show_list("mc"))
            )

        logout = find(self, "logoutBtn") or find(self, "btnLogout")
        if logout:
            logout.clicked.connect(self.ctrl.open_login)

        back = find(self, "backFromCardBtn")
        if back:
            back.clicked.connect(lambda: self._goto(P_CATALOG))
        open_card = find(self, "openCardBtn")
        if open_card:
            open_card.clicked.connect(self._open_selected_card)
        if find(self, "addReviewBtn"):
            find(self, "addReviewBtn").clicked.connect(lambda: self._goto(P_REVIEW))

    def _goto(self, page: int):
        if self.stack:
            self.stack.setCurrentIndex(page)
        if page == P_CATALOG:
            if getattr(self, "_catalog_mode", "est") not in (
                "dishes", "recipes", "mc", "trash", "reviews"
            ):
                self._catalog_mode = "est"
            self._update_ctx_labels()
            self._configure_search_bar(getattr(self, "_catalog_mode", "est"))
            self._load_catalog()
        elif page == P_CREATE_EST:
            if self._edit_est_id is None:
                self._clear_est_form()
        elif page == P_CREATE_DISH:
            # если пришли не из «Редактировать» — новая запись
            # _edit_dish_id сбрасывается только при явном «+»
            self._prepare_dish_form()
        elif page == P_CREATE_RECIPE:
            self._prepare_recipe_form()
        elif page == P_CREATE_MC:
            self._prepare_mc_form()
        elif page == P_REVIEW:
            self._prepare_review_form()
        elif page == P_USERS:
            self._ensure_ctx_buttons()
            self._load_users()
        elif page == P_AUDIT:
            self._load_audit()
        elif page == P_SETTINGS:
            self._ensure_ctx_buttons()
            self._load_settings()

    def _apply_role_restrictions(self):
        """
        guest   — только просмотр
        user    — просмотр + отзывы + настройки (тема)
        operator — + CRUD
        manager  — + импорт/экспорт/синк/backup
        admin    — + пользователи/аудит/2FA
        """
        role = (self.user.get("role_code") or "guest").lower()
        # синхронизируем флаги на случай рассинхрона
        is_admin = role == "admin"
        is_manager = role in ("manager", "admin")
        can_edit = role in ("operator", "manager", "admin")
        is_guest = role == "guest"
        self.user["is_admin"] = is_admin
        self.user["is_manager"] = is_manager
        self.user["can_edit"] = can_edit

        # Каталог — всем
        for name in ("navCatalog", "navDishes", "navRecipes", "navMc",
                     "btnCatalog", "btnEstablishments"):
            w = find(self, name)
            if w:
                w.setVisible(True)

        # CRUD-кнопки — только operator+
        for name in ("addEstBtn", "editEstBtn", "delEstBtn", "editCardBtn", "delCardBtn",
                     "btnNewEst", "btnNewDish", "btnNewRecipe", "btnNewMC",
                     "openCardBtn"):
            w = find(self, name)
            if w:
                # openCardBtn: просмотр карточки можно всем; hide only edit/del handled below
                if name == "openCardBtn":
                    w.setVisible(True)
                else:
                    w.setVisible(can_edit)

        # Отзывы — не guest
        for name in ("addReviewBtn", "btnReview"):
            w = find(self, name)
            if w:
                w.setVisible(not is_guest)

        # Импорт / экспорт / синк — manager+
        for name in ("navImport", "navExport", "navSync",
                     "btnImport", "btnExport", "btnSync"):
            w = find(self, name)
            if w:
                w.setVisible(is_manager)

        # Пользователи / аудит — только admin
        for name in ("navUsers", "navAudit", "btnUsers", "btnAudit"):
            w = find(self, name)
            if w:
                w.setVisible(is_admin)

        # Настройки — не guest (тема)
        for name in ("navSettings", "btnSettings"):
            w = find(self, name)
            if w:
                w.setVisible(not is_guest)

        # Backup-кнопки — manager+
        for name in ("settingsBackupBtn", "settingsAutoBackupBtn", "settingsBackupFolderBtn",
                     "settingsToggleAutoBackupBtn", "settingsMailCfgBtn", "settingsMailBackupBtn"):
            w = find(self, name)
            if w:
                w.setVisible(is_manager)

        # 2FA — admin
        w = find(self, "settings2faBtn")
        if w:
            w.setVisible(is_admin)

        # Очистка кэша и прочие admin-виджеты настроек, если есть
        for name in ("clearCacheBtn",):
            w = find(self, name)
            if w:
                w.setVisible(is_manager)

        w = find(self, "exportCardBtn")
        if w:
            w.setVisible(can_edit)

        # На всякий случай спрятать создание сущностей в меню
        for name in ("btnCard",):
            w = find(self, name)
            if w and not can_edit:
                # карточка заведения по выбору — ок; не трогаем
                pass

        logger.info("RBAC: role=%s can_edit=%s manager=%s admin=%s", role, can_edit, is_manager, is_admin)

    # ─── Каталог заведений ───────────────────────────────────
    def _bind_catalog(self):
        search_btn = find(self, "searchBtn")
        if search_btn:
            search_btn.clicked.connect(self._load_catalog)
        search_edit = find(self, "searchEdit")
        if search_edit is not None:
            self._search_timer = QTimer(self)
            self._search_timer.setSingleShot(True)
            self._search_timer.setInterval(250)
            self._search_timer.timeout.connect(self._load_catalog)
            if hasattr(search_edit, "returnPressed"):
                search_edit.returnPressed.connect(self._load_catalog)
            if hasattr(search_edit, "textChanged"):
                search_edit.textChanged.connect(lambda *_: self._search_timer.start())
        for fname in ("typeFilter", "cityFilter"):
            combo = find(self, fname)
            if combo is not None and hasattr(combo, "currentIndexChanged"):
                combo.currentIndexChanged.connect(lambda *_: self._load_catalog())

        add_btn = find(self, "addEstBtn")
        if add_btn:
            add_btn.clicked.connect(lambda: self._goto(P_CREATE_EST))
        edit_btn = find(self, "editEstBtn")
        if edit_btn:
            edit_btn.clicked.connect(self._edit_selected_est)
        del_btn = find(self, "delEstBtn")
        if del_btn:
            del_btn.clicked.connect(self._delete_selected_est)

        table = find(self, "estTable")
        if table:
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.doubleClicked.connect(self._on_table_double_click)
            table.itemSelectionChanged.connect(self._on_est_selected)
        # Кнопки карточки
        if find(self, "editCardBtn"):
            find(self, "editCardBtn").clicked.connect(self._edit_from_card)
        if find(self, "delCardBtn"):
            find(self, "delCardBtn").clicked.connect(self._delete_from_card)
        if find(self, "exportCardBtn"):
            find(self, "exportCardBtn").clicked.connect(self._export_card)

    def _show_list(self, mode: str):
        self._catalog_mode = mode
        self._page_num = 0
        self._update_ctx_labels()
        self._configure_search_bar(mode)
        if self.stack:
            self.stack.setCurrentIndex(P_CATALOG)
        # Кнопка «+ Добавить» ведёт на нужную форму
        add_btn = find(self, "addEstBtn")
        if add_btn:
            if mode == "dishes":
                add_btn.setText("+ Блюдо")
                try:
                    add_btn.clicked.disconnect()
                except Exception:
                    pass
                add_btn.clicked.connect(lambda: (setattr(self, "_edit_dish_id", None), self._goto(P_CREATE_DISH)))
            elif mode == "recipes":
                add_btn.setText("+ Рецепт")
                try:
                    add_btn.clicked.disconnect()
                except Exception:
                    pass
                add_btn.clicked.connect(lambda: self._goto(P_CREATE_RECIPE))
            elif mode == "mc":
                add_btn.setText("+ Мастер-класс")
                try:
                    add_btn.clicked.disconnect()
                except Exception:
                    pass
                add_btn.clicked.connect(lambda: self._goto(P_CREATE_MC))
            else:
                add_btn.setText("+ Добавить")
                try:
                    add_btn.clicked.disconnect()
                except Exception:
                    pass
                add_btn.clicked.connect(
                    lambda: (setattr(self, "_edit_est_id", None),
                             self._clear_est_form(),
                             self._goto(P_CREATE_EST))
                )
        self._load_catalog()

    def _load_catalog(self):
        table = find(self, "estTable")
        if table is None:
            return
        mode = getattr(self, "_catalog_mode", "est")
        query = self._search_query()
        title = find(self, "catalogTitle")
        try:
            if mode == "dishes":
                if title:
                    set_text(title, "Блюда")
                self._fill_table_dishes(table, query)
            elif mode == "recipes":
                if title:
                    set_text(title, "Рецепты")
                self._fill_table_recipes(table, query)
            elif mode == "mc":
                if title:
                    set_text(title, "Мастер-классы")
                self._fill_table_mc(table, query)
            elif mode == "trash":
                if title:
                    set_text(title, "Корзина")
                self._fill_table_trash(table, query)
            elif mode == "reviews":
                if title:
                    set_text(title, "Отзывы (модерация)")
                self._fill_table_reviews(table, query)
            else:
                self._catalog_mode = "est"
                if title:
                    set_text(title, "Заведения")
                self._fill_table_est(table, query)
        except Exception as e:
            show_error(self, "Ошибка", f"Не удалось загрузить:\n{e}")
            traceback.print_exc()



    def _configure_search_bar(self, mode: str):
        """Разная панель поиска/фильтров под раздел."""
        se = find(self, "searchEdit")
        type_c = find(self, "typeFilter")
        city_c = find(self, "cityFilter")

        # скрыть стандартные, потом включить нужные
        if type_c:
            type_c.setVisible(False)
        if city_c:
            city_c.setVisible(False)

        hints = {
            "est": "Поиск заведения: название, улица, телефон...",
            "dishes": "Поиск блюда: название, категория, кухня, заведение...",
            "recipes": "Поиск рецепта: блюдо, ингредиенты, сложность...",
            "mc": "Поиск МК: название, ведущий, статус...",
            "trash": "Поиск в корзине...",
            "reviews": "Поиск отзыва: автор, текст, статус...",
        }
        if se is not None and hasattr(se, "setPlaceholderText"):
            se.setPlaceholderText(hints.get(mode, "Поиск..."))
            se.setVisible(True)

        if mode == "est":
            if type_c:
                type_c.setVisible(True)
                # актуальные типы
                types = ["Все типы", "ресторан", "кафе", "этно-кафе", "столовая"]
                cur = type_c.currentText() if type_c.count() else "Все типы"
                type_c.blockSignals(True)
                type_c.clear()
                type_c.addItems(types)
                idx = type_c.findText(cur)
                type_c.setCurrentIndex(idx if idx >= 0 else 0)
                type_c.blockSignals(False)
            if city_c:
                city_c.setVisible(True)
                cities = ["Все города", "Сыктывкар", "Ухта", "Воркута"]
                cur = city_c.currentText() if city_c.count() else "Все города"
                city_c.blockSignals(True)
                city_c.clear()
                city_c.addItems(cities)
                # всегда сбрасываем на «Все города», чтобы данные совпадали у ролей
                city_c.setCurrentIndex(0)
                city_c.blockSignals(False)
        elif mode == "dishes":
            if type_c:
                type_c.setVisible(True)
                cats = ["Все категории", "выпечка", "основное", "суп", "десерт", "напиток"]
                type_c.blockSignals(True)
                type_c.clear()
                type_c.addItems(cats)
                type_c.setCurrentIndex(0)
                type_c.blockSignals(False)
            # cityFilter не для блюд
        elif mode == "recipes":
            if type_c:
                type_c.setVisible(True)
                type_c.blockSignals(True)
                type_c.clear()
                type_c.addItems(["Любая сложность", "лёгкая", "средняя", "сложная"])
                type_c.setCurrentIndex(0)
                type_c.blockSignals(False)
        elif mode == "mc":
            if type_c:
                type_c.setVisible(True)
                type_c.blockSignals(True)
                type_c.clear()
                type_c.addItems(["Все статусы", "new", "in_progress", "completed", "cancelled"])
                type_c.setCurrentIndex(0)
                type_c.blockSignals(False)
        # trash / reviews — только строка поиска

    def _extra_filter_value(self) -> str:
        """Значение левого комбо (тип/категория/сложность/статус)."""
        type_c = find(self, "typeFilter")
        if not type_c or not type_c.isVisible():
            return ""
        v = (type_c.currentText() or "").strip()
        if v.startswith("Все") or v.startswith("Любая"):
            return ""
        return v

    def _search_query(self) -> str:
        """Текст из строки поиска (надёжно)."""
        se = find(self, "searchEdit")
        if se is None:
            se = self.findChild(QLineEdit, "searchEdit")
        if se is None:
            for w in self.findChildren(QLineEdit):
                if w.objectName() == "searchEdit":
                    se = w
                    break
        return get_text(se).lower() if se is not None else ""

    def _match(self, query: str, *parts) -> bool:
        """True если query пуст или есть в любом из текстов."""
        if not query:
            return True
        blob = " ".join(str(p or "") for p in parts).lower()
        return query in blob

    def _fill_table_est(self, table, query: str):
        type_filter = ""
        city_filter = ""
        combo = find(self, "typeFilter")
        if combo and hasattr(combo, "currentText"):
            type_filter = (combo.currentText() or "").strip()
            if type_filter in ("Все", "Все типы", ""):
                type_filter = ""
        city_combo = find(self, "cityFilter")
        if city_combo and hasattr(city_combo, "currentText"):
            city_filter = (city_combo.currentText() or "").strip()
            if city_filter in ("Все", "Все города", ""):
                city_filter = ""
        with get_session() as session:
            stmt = (
                select(Establishment)
                .where(Establishment.deleted_at.is_(None))
                .order_by(Establishment.name)
            )
            if query:
                q = f"%{query}%"
                stmt = stmt.where(or_(
                    Establishment.name.ilike(q),
                    Establishment.address.ilike(q),
                    Establishment.type.ilike(q),
                    Establishment.description.ilike(q),
                    Establishment.phone.ilike(q),
                ))
            if type_filter:
                # точное или вхождение (кафе ⊂ этно-кафе не нужно — ilike по типу)
                stmt = stmt.where(Establishment.type.ilike(f"%{type_filter}%"))
            if city_filter:
                stmt = stmt.where(Establishment.address.ilike(f"%{city_filter}%"))
            rows = session.scalars(stmt).all()
        total = len(rows)
        page = max(0, getattr(self, "_page_num", 0))
        size = getattr(self, "_page_size", 25)
        max_page = max(0, (total - 1) // size) if total else 0
        if page > max_page:
            page = max_page
            self._page_num = page
        slice_rows = rows[page * size:(page + 1) * size]
        table.setRowCount(0)
        table.setColumnCount(7)
        table.setHorizontalHeaderLabels(
            ["ID", "Название", "Тип", "Адрес", "Телефон", "Статус", "Координаты"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        for r in slice_rows:
            row = table.rowCount()
            table.insertRow(row)
            coords = f"{r.latitude}, {r.longitude}" if r.latitude and r.longitude else ""
            for col, val in enumerate([
                str(r.id), r.name, r.type, r.address, r.phone or "", r.status, coords
            ]):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"Заведений: {total} | стр. {page+1}/{max_page+1} (по {size})")

    def _fill_table_dishes(self, table, query: str):
        """Все блюда (одинаково для всех ролей). Поиск по названию/категории/заведению."""
        with get_session() as session:
            stmt = select(Dish).where(Dish.deleted_at.is_(None)).order_by(Dish.name)
            rows = session.scalars(stmt).all()
            est_names = {}
            for d in rows:
                if d.establishment_id not in est_names:
                    est = session.get(Establishment, d.establishment_id)
                    est_names[d.establishment_id] = est.name if est else "?"
            cat = self._extra_filter_value() if getattr(self, "_catalog_mode", "") == "dishes" else ""
            if query or cat:
                rows = [
                    d for d in rows
                    if (not cat or (d.category or "") == cat)
                    and self._match(
                        query, d.name, d.category, d.national_cuisine,
                        d.description, d.status,
                        est_names.get(d.establishment_id, ""),
                    )
                ]
        title = find(self, "catalogTitle")
        if title:
            set_text(title, "Блюда")
        table.setRowCount(0)
        table.setColumnCount(7)
        table.setHorizontalHeaderLabels(
            ["ID", "Фото", "Название", "Категория", "Кухня", "Заведение", "Традиц."]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        table.setColumnWidth(1, 72)
        table.setColumnHidden(0, True)
        table.setIconSize(__import__("PySide6.QtCore", fromlist=["QSize"]).QSize(64, 48))
        from PySide6.QtGui import QPixmap, QIcon
        from PySide6.QtCore import Qt as QtC
        for d in rows:
            row = table.rowCount()
            table.insertRow(row)
            table.setRowHeight(row, 56)
            table.setItem(row, 0, QTableWidgetItem(str(d.id)))
            # фото
            photo_item = QTableWidgetItem()
            custom = self._dish_photo_path_for(d.id)
            try:
                img_path = custom if custom else image_for_dish(d.name, d.category)
            except Exception:
                img_path = image_for_category(d.category)
            if img_path:
                pix = QPixmap(str(img_path))
                if not pix.isNull():
                    photo_item.setIcon(QIcon(pix.scaled(64, 48, QtC.KeepAspectRatio, QtC.SmoothTransformation)))
            table.setItem(row, 1, photo_item)
            for col, val in enumerate([
                d.name, d.category, d.national_cuisine or "",
                est_names.get(d.establishment_id, ""), "Да" if d.is_traditional else "Нет",
            ], start=2):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"Блюд: {len(rows)} | двойной клик — открыть с фото")

    def _fill_table_recipes(self, table, query: str):
        with get_session() as session:
            rows = session.scalars(
                select(Recipe).where(Recipe.deleted_at.is_(None)).order_by(Recipe.id.desc())
            ).all()
            dish_names = {}
            for r in rows:
                if r.dish_id not in dish_names:
                    dish = session.get(Dish, r.dish_id)
                    dish_names[r.dish_id] = dish.name if dish else "?"
        diff = self._extra_filter_value() if getattr(self, "_catalog_mode", "") == "recipes" else ""
        if query or diff:
            rows = [
                r for r in rows
                if (not diff or (r.difficulty or "") == diff)
                and self._match(
                    query,
                    dish_names.get(r.dish_id, ""),
                    r.difficulty,
                    r.ingredients,
                    r.cooking_steps,
                    str(r.cooking_time_min),
                )
            ]
        table.setRowCount(0)
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(
            ["ID", "Блюдо", "Сложность", "Время (мин)", "Ингредиенты"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            for col, val in enumerate([
                str(r.id), dish_names.get(r.dish_id, ""), r.difficulty,
                str(r.cooking_time_min), (r.ingredients or "")[:60],
            ]):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"Рецептов: {len(rows)}")

    def _fill_table_mc(self, table, query: str):
        with get_session() as session:
            stmt = (
                select(MasterClass).where(MasterClass.deleted_at.is_(None))
                .order_by(MasterClass.event_datetime.desc())
            )
            rows = session.scalars(stmt).all()
            st = self._extra_filter_value() if getattr(self, "_catalog_mode", "") == "mc" else ""
            if query or st:
                rows = [
                    r for r in rows
                    if (not st or (r.status or "") == st)
                    and self._match(
                        query, r.name, r.host, r.status,
                        r.youtube_url, r.youtube_video_id,
                        str(r.event_datetime),
                    )
                ]
        table.setRowCount(0)
        table.setColumnCount(7)
        table.setHorizontalHeaderLabels(
            ["ID", "Название", "Дата", "Ведущий", "Статус", "Длительность", "Видео"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            has_video = "▶ YouTube" if (r.youtube_url or r.youtube_video_id) else "—"
            for col, val in enumerate([
                str(r.id), r.name, str(r.event_datetime), r.host, r.status,
                f"{r.duration_minutes} мин", has_video,
            ]):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"МК: {len(rows)} | Двойной клик = открыть видео")

    def _fill_table_trash(self, table, query: str):
        with get_session() as session:
            rows = session.scalars(
                select(Establishment).where(Establishment.deleted_at.is_not(None))
                .order_by(Establishment.deleted_at.desc())
            ).all()
        if query:
            rows = [r for r in rows if self._match(query, r.name, r.type, r.address, r.phone)]
        table.setRowCount(0)
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(["ID", "Название", "Тип", "Адрес", "Удалено"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            for col, val in enumerate([
                str(r.id), r.name, r.type, r.address, str(r.deleted_at),
            ]):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"Корзина: {len(rows)} | «Редактировать» = восстановить")

    def _fill_table_reviews(self, table, query: str):
        with get_session() as session:
            rows = session.scalars(
                select(Review).where(Review.deleted_at.is_(None))
                .order_by(Review.created_at.desc())
            ).all()
        if query:
            rows = [
                r for r in rows
                if self._match(query, r.author_name, r.status, r.text, str(r.rating))
            ]
        table.setRowCount(0)
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(
            ["ID", "Автор", "Оценка", "Статус", "Текст", "Дата"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            for col, val in enumerate([
                str(r.id), r.author_name, str(r.rating), r.status,
                (r.text or "")[:80], str(r.review_date),
            ]):
                table.setItem(row, col, QTableWidgetItem(val))
        show_toast(self, f"Отзывов: {len(rows)} | Ред.=одобрить, Удал.=отклонить")

    def _get_selected_est_id(self) -> int | None:
        table = find(self, "estTable")
        if table is None:
            return None
        rows = table.selectionModel().selectedRows()
        if not rows:
            return None
        item = table.item(rows[0].row(), 0)
        if item is None:
            return None
        try:
            return int(item.text())
        except ValueError:
            return None

    def _on_est_selected(self):
        """Обновить панель «Выбрано» при клике по строке."""
        if getattr(self, "_catalog_mode", "est") != "est":
            return
        est_id = self._get_selected_est_id()
        if est_id is None:
            return
        self._selected_est_id = est_id
        try:
            with get_session() as session:
                est = session.get(Establishment, est_id)
                if not est:
                    return
                # средний рейтинг
                ratings = session.scalars(
                    select(Review.rating).where(
                        Review.establishment_id == est_id,
                        Review.status == "approved",
                        Review.deleted_at.is_(None),
                    )
                ).all()
            set_text(find(self, "selName"), est.name)
            set_text(find(self, "selType"), est.type)
            set_text(find(self, "selAddr"), est.address)
            if ratings:
                avg = sum(ratings) / len(ratings)
                set_text(find(self, "selRating"), f"★ {avg:.1f} ({len(ratings)})")
            else:
                set_text(find(self, "selRating"), "★ —")
        except Exception:
            pass

    def _on_table_double_click(self, index):
        """Двойной клик по строке — открыть карточку / блюдо / видео."""
        table = find(self, "estTable")
        if table is None or index is None:
            return
        item = table.item(index.row(), 0)
        if item is None:
            return
        try:
            row_id = int(item.text())
        except ValueError:
            return
        table.selectRow(index.row())
        self._open_by_id(row_id)

    def _open_selected_card(self):
        row_id = self._get_selected_est_id()
        if row_id is None:
            show_info(self, "Внимание", "Выберите строку в таблице")
            return
        self._open_by_id(row_id)

    def _open_by_id(self, row_id: int):
        mode = getattr(self, "_catalog_mode", "est")

        # МК — открыть YouTube-видео
        if mode == "mc":
            try:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                with get_session() as session:
                    mc = session.get(MasterClass, row_id)
                    if not mc:
                        return
                    url = mc.youtube_url
                    if not url and mc.youtube_video_id:
                        url = video_url(mc.youtube_video_id)
                    name = mc.name
                    # если ссылки нет — ищем через YouTube API
                    if not url:
                        data = search_videos(session, f"{name} рецепт кухня", max_results=3)
                        vid = first_video_id(data)
                        if vid:
                            url = video_url(vid)
                            mc.youtube_video_id = vid
                            mc.youtube_url = url
                            session.commit()
                if url:
                    QDesktopServices.openUrl(QUrl(url))
                    show_toast(self, f"YouTube: {name}")
                else:
                    show_info(self, "Видео",
                              f"Не найдено видео для «{name}».\n"
                              "Проверьте YOUTUBE_API_KEY в .env")
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # Блюда — карточка с описанием и картинкой
        if mode == "dishes":
            self._show_dish_card(row_id)
            return
        # Рецепты — показать шаги
        if mode == "recipes":
            self._show_recipe_card(row_id)
            return

        if mode != "est":
            return
        self._selected_est_id = row_id
        self._show_est_card(row_id)
        if self.stack:
            self.stack.setCurrentIndex(P_CARD)


    def _show_dish_card(self, dish_id: int):
        """Окно блюда: фото + описание (двойной клик)."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
        from PySide6.QtGui import QPixmap
        try:
            with get_session() as session:
                d = session.get(Dish, dish_id)
                if not d or d.deleted_at:
                    show_error(self, "Ошибка", "Блюдо не найдено")
                    return
                est = session.get(Establishment, d.establishment_id)
                data = {
                    "id": d.id,
                    "name": d.name,
                    "category": d.category or "",
                    "cuisine": d.national_cuisine or "коми",
                    "desc": d.description or "Описание пока не добавлено.",
                    "trad": "Да" if d.is_traditional else "Нет",
                    "est": est.name if est else "—",
                    "status": d.status or "",
                }
            dlg = QDialog(self)
            dlg.setWindowTitle(f"Блюдо: {data['name']}")
            dlg.resize(480, 560)
            lay = QVBoxLayout(dlg)

            title = QLabel(f"<h2>{data['name']}</h2>")
            title.setTextFormat(Qt.RichText)
            lay.addWidget(title)

            custom = self._dish_photo_path_for(data["id"])
            try:
                img_path = custom if custom else image_for_dish(data["name"], data["category"])
            except Exception:
                img_path = custom or image_for_category(data["category"])

            img = QLabel()
            img.setAlignment(Qt.AlignCenter)
            img.setMinimumHeight(280)
            img.setStyleSheet("background:#1a1a1a; border-radius:12px;")
            if img_path:
                pix = QPixmap(str(img_path))
                if not pix.isNull():
                    img.setPixmap(pix.scaled(420, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                else:
                    img.setText("Нет фото")
            else:
                img.setText("Нет фото")
            lay.addWidget(img)

            info = QLabel(
                f"<div style='line-height:1.55'>"
                f"<p><b>Категория:</b> {data['category']} &nbsp;|&nbsp; "
                f"<b>Кухня:</b> {data['cuisine']}</p>"
                f"<p><b>Заведение:</b> {data['est']}<br>"
                f"<b>Традиционное:</b> {data['trad']} &nbsp;|&nbsp; "
                f"<b>Статус:</b> {data['status']}</p>"
                f"<p style='margin-top:10px'><b>Описание</b><br>{data['desc']}</p>"
                f"</div>"
            )
            info.setWordWrap(True)
            info.setTextFormat(Qt.RichText)
            lay.addWidget(info)

            btn = QPushButton("Закрыть")
            btn.clicked.connect(dlg.accept)
            lay.addWidget(btn)
            dlg.exec()
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    def _show_recipe_card(self, recipe_id: int):
        """Окно рецепта: красивые ингредиенты + пошагово."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QTextEdit, QFrame
        try:
            with get_session() as session:
                r = session.get(Recipe, recipe_id)
                if not r:
                    show_error(self, "Ошибка", "Рецепт не найден")
                    return
                dish = session.get(Dish, r.dish_id) if r.dish_id else None
                dname = dish.name if dish else "—"
                steps_raw = r.cooking_steps or ""
                ings_raw = r.ingredients or ""
                diff = r.difficulty
                tmin = r.cooking_time_min
            steps = format_recipe_steps(steps_raw)
            # ингредиенты — каждый с новой строки
            ings = ings_raw.replace(";", "\n").replace(",", "\n") if ings_raw and "\n" not in ings_raw else ings_raw
            ings_lines = [ln.strip(" •-") for ln in ings.replace("\r", "").split("\n") if ln.strip()]
            ings_fmt = "\n".join(f"• {ln}" for ln in ings_lines) if ings_lines else "• не указаны"

            dlg = QDialog(self)
            dlg.setWindowTitle(f"Рецепт — {dname}")
            dlg.resize(540, 580)
            lay = QVBoxLayout(dlg)
            lay.setSpacing(10)

            title = QLabel(f"<h2 style='margin:0'>{dname}</h2>")
            title.setTextFormat(Qt.RichText)
            lay.addWidget(title)

            meta = QLabel(
                f"<span style='color:#888'>Сложность: <b>{diff}</b> &nbsp;·&nbsp; "
                f"Время: <b>{tmin} мин</b></span>"
            )
            meta.setTextFormat(Qt.RichText)
            lay.addWidget(meta)

            line = QFrame()
            line.setFrameShape(QFrame.HLine)
            lay.addWidget(line)

            lay.addWidget(QLabel("<b>Ингредиенты</b>"))
            te1 = QTextEdit()
            te1.setReadOnly(True)
            te1.setPlainText(ings_fmt)
            te1.setMaximumHeight(140)
            te1.setStyleSheet("font-size:13px; padding:8px;")
            lay.addWidget(te1)

            lay.addWidget(QLabel("<b>Пошаговое приготовление</b>"))
            te2 = QTextEdit()
            te2.setReadOnly(True)
            te2.setPlainText(steps)
            te2.setStyleSheet("font-size:13px; padding:8px; line-height:1.4;")
            lay.addWidget(te2)

            btn = QPushButton("Закрыть")
            btn.setMinimumHeight(36)
            btn.clicked.connect(dlg.accept)
            lay.addWidget(btn)
            dlg.exec()
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    def _show_est_card(self, est_id: int):
        """Карточка заведения: название, блюда, отзывы, карта."""
        from PySide6.QtWidgets import QLabel, QVBoxLayout, QPushButton, QGroupBox
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        try:
            with get_session() as session:
                est = session.get(Establishment, est_id)
                if not est or est.deleted_at:
                    show_error(self, "Ошибка", "Заведение не найдено")
                    return
                dishes = session.scalars(
                    select(Dish).where(
                        Dish.establishment_id == est_id,
                        Dish.deleted_at.is_(None),
                    )
                ).all()
                reviews = session.scalars(
                    select(Review).where(
                        Review.establishment_id == est_id,
                        Review.deleted_at.is_(None),
                        Review.status == "approved",
                    )
                ).all()
                # snapshot данных (сессия закроется)
                est_data = {
                    "id": est.id, "name": est.name, "address": est.address,
                    "type": est.type, "phone": est.phone or "—",
                    "desc": est.description or "—",
                    "lat": float(est.latitude) if est.latitude else None,
                    "lon": float(est.longitude) if est.longitude else None,
                }
                dish_list = [(d.name, d.category) for d in dishes]
                rev_list = [(r.author_name, r.rating, r.text[:80]) for r in reviews]

            # Заголовок
            set_text(find(self, "cardTitle"), est_data["name"])
            set_text(find(self, "selName"), est_data["name"])
            set_text(find(self, "selType"), est_data["type"])
            set_text(find(self, "selAddr"), est_data["address"])

            # --- Блок «О заведении»: ищем QGroupBox на pageCard и обновляем QLabel ---
            page = find(self, "pageCard")
            if page:
                groups = page.findChildren(QGroupBox)
                for gb in groups:
                    title = gb.title() if hasattr(gb, "title") else ""
                    labels = gb.findChildren(QLabel)
                    if "заведен" in title.lower() or "о заведен" in title.lower():
                        texts = [
                            f"Тип: {est_data['type']}",
                            f"Адрес: {est_data['address']}",
                            f"Тел: {est_data['phone']}",
                            f"Описание: {est_data['desc'][:120]}",
                        ]
                        for i, lab in enumerate(labels):
                            if i < len(texts):
                                lab.setText(texts[i])
                            else:
                                lab.setText("")
                    elif "блюд" in title.lower():
                        if not dish_list:
                            if labels:
                                labels[0].setText("Нет блюд")
                            for lab in labels[1:]:
                                lab.setText("")
                        else:
                            for i, lab in enumerate(labels):
                                if i < len(dish_list):
                                    n, c = dish_list[i]
                                    lab.setText(f"• {n} ({c})")
                                else:
                                    lab.setText("")
                    elif "отзыв" in title.lower():
                        # оставляем кнопку addReviewBtn, обновляем только QLabel
                        text_labels = [lb for lb in labels]
                        if not rev_list:
                            if text_labels:
                                text_labels[0].setText("Пока нет отзывов")
                            for lab in text_labels[1:]:
                                lab.setText("")
                        else:
                            for i, lab in enumerate(text_labels):
                                if i < len(rev_list):
                                    a, rt, tx = rev_list[i]
                                    lab.setText(f"{'★' * int(rt)} {a}: {tx}")
                                else:
                                    lab.setText("")

            # --- Карта (картинка OSM + клик открывает место) ---
            self._render_map(est_data)

            show_toast(self, f"{est_data['name']}: блюд {len(dish_list)}, отзывов {len(rev_list)}")
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    def _render_map(self, est_data: dict):
        """Локальная карта-схема + точный переход в 2GIS по адресу/координатам."""
        from PySide6.QtWidgets import QLabel, QVBoxLayout, QPushButton
        from PySide6.QtGui import QPixmap, QDesktopServices, QCursor, QPainter, QColor, QFont, QPen, QBrush
        from PySide6.QtCore import QUrl, QPoint
        from urllib.parse import quote

        map_frame = find(self, "mapFrame")
        if map_frame is None:
            return
        lay = map_frame.layout()
        if lay is None:
            lay = QVBoxLayout(map_frame)
            map_frame.setLayout(lay)
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        lat, lon = est_data.get("lat"), est_data.get("lon")
        name = (est_data.get("name") or "").strip()
        address = (est_data.get("address") or "").strip()

        # 2GIS: приоритет — поиск по полному адресу (точнее для улицы)
        search_q = address if address else (name or "Сыктывкар")
        # для Сыктывкара явно указываем город в пути
        city_slug = "syktyvkar"
        if "ухта" in search_q.lower():
            city_slug = "ukhta"
        elif "воркута" in search_q.lower():
            city_slug = "vorkuta"
        twogis_search = f"https://2gis.ru/{city_slug}/search/{quote(search_q)}"
        if lat and lon:
            twogis_geo = f"https://2gis.ru/geo/{lon}%2C{lat}"
        else:
            twogis_geo = twogis_search

        hdr = QLabel(f"<b>{name}</b><br>📍 {address}")
        hdr.setWordWrap(True)
        hdr.setAlignment(Qt.AlignCenter)
        lay.addWidget(hdr)

        # Красивая локальная карта (без интернета)
        w, h = 560, 260
        pix = QPixmap(w, h)
        pix.fill(QColor("#0d1f17"))
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        # «парки»
        p.setBrush(QBrush(QColor("#143d2a")))
        p.setPen(Qt.NoPen)
        p.drawEllipse(40, 30, 120, 90)
        p.drawEllipse(400, 140, 140, 100)
        # сетка кварталов
        p.setPen(QPen(QColor("#1f4d38"), 1))
        for x in range(0, w, 40):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 40):
            p.drawLine(0, y, w, y)
        # главные «улицы»
        p.setPen(QPen(QColor("#4caf7a"), 5))
        p.drawLine(0, h // 2, w, h // 2)
        p.setPen(QPen(QColor("#3d9b6a"), 4))
        p.drawLine(w // 2, 0, w // 2, h)
        p.drawLine(80, 40, 480, 220)
        # метка
        cx, cy = w // 2, h // 2 - 10
        p.setBrush(QBrush(QColor("#e53935")))
        p.setPen(QPen(QColor("#ffffff"), 3))
        p.drawEllipse(cx - 18, cy - 18, 36, 36)
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawEllipse(cx - 6, cy - 6, 12, 12)
        # подпись
        p.setPen(QColor("#e8ffe8"))
        p.setFont(QFont("Segoe UI", 11, QFont.Bold))
        p.drawText(12, 22, "2GIS · точка заведения")
        p.setFont(QFont("Segoe UI", 10))
        p.drawText(12, h - 36, name[:40])
        p.drawText(12, h - 16, address[:55])
        if lat and lon:
            p.drawText(w - 160, 22, f"{float(lat):.5f}, {float(lon):.5f}")
        p.end()

        map_label = QLabel()
        map_label.setAlignment(Qt.AlignCenter)
        map_label.setPixmap(pix)
        map_label.setCursor(QCursor(Qt.PointingHandCursor))
        map_label.setToolTip("Нажмите — открыть адрес в 2GIS")
        map_label.mousePressEvent = lambda e, u=twogis_search: QDesktopServices.openUrl(QUrl(u))
        lay.addWidget(map_label)

        btn1 = QPushButton("Открыть адрес в 2GIS (улица)")
        btn1.setStyleSheet("font-weight:bold;padding:10px;")
        btn1.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(twogis_search)))
        lay.addWidget(btn1)

        if lat and lon:
            btn2 = QPushButton("Открыть точку по координатам в 2GIS")
            btn2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(twogis_geo)))
            lay.addWidget(btn2)
            lab = QLabel(f"Координаты: {float(lat):.5f}, {float(lon):.5f}")
            lab.setAlignment(Qt.AlignCenter)
            lay.addWidget(lab)

    def _edit_from_card(self):
        if not self._selected_est_id:
            return
        self._edit_est_id = self._selected_est_id
        self._fill_est_form(self._selected_est_id)
        self._goto(P_CREATE_EST)

    def _delete_from_card(self):
        if not self._selected_est_id or not self.user["can_edit"]:
            return
        if not show_confirm(self, "Удаление", "Мягко удалить это заведение?"):
            return
        try:
            with get_session() as session:
                est = session.get(Establishment, self._selected_est_id)
                if est:
                    est.deleted_at = datetime.utcnow()
                    log_action(session, self.user["id"], "soft_delete",
                               "establishment", est.id, old_values={"name": est.name})
                    session.commit()
            show_toast(self, "Удалено в корзину")
            self._catalog_mode = "est"
            self._goto(P_CATALOG)
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _export_card(self):
        if not self._selected_est_id:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт карточки", f"est_{self._selected_est_id}.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            with get_session() as session:
                est = session.get(Establishment, self._selected_est_id)
                if not est:
                    return
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["id", "name", "type", "address", "phone", "lat", "lon"])
                w.writerow([est.id, est.name, est.type, est.address, est.phone,
                            est.latitude, est.longitude])
            show_info(self, "Экспорт", path)
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _edit_selected_est(self):
        """Контекстное действие в зависимости от режима каталога."""
        mode = getattr(self, "_catalog_mode", "est")
        row_id = self._get_selected_est_id()
        if row_id is None:
            show_info(self, "Внимание", "Выберите строку в таблице")
            return

        # Корзина → восстановление
        if mode == "trash":
            if not self.user["can_edit"]:
                show_error(self, "Доступ", "Недостаточно прав")
                return
            try:
                with get_session() as session:
                    est = session.get(Establishment, row_id)
                    if est:
                        est.deleted_at = None
                        log_action(session, self.user["id"], "restore",
                                   "establishment", row_id, new_values={"name": est.name})
                        session.commit()
                show_toast(self, "Заведение восстановлено")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # МК → смена статуса (машина состояний)
        if mode == "mc":
            if not self.user["can_edit"]:
                show_error(self, "Доступ", "Недостаточно прав")
                return
            transitions = {
                "new": "in_progress",
                "in_progress": "completed",
                "completed": "new",
                "cancelled": "new",
            }
            try:
                with get_session() as session:
                    mc = session.get(MasterClass, row_id)
                    if not mc:
                        return
                    old = mc.status
                    mc.status = transitions.get(old, "new")
                    log_action(session, self.user["id"], "status_change",
                               "master_class", row_id,
                               old_values={"status": old},
                               new_values={"status": mc.status})
                    session.commit()
                    show_toast(self, f"Статус МК: {old} → {mc.status}")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # Отзывы → одобрить
        if mode == "reviews":
            if not (self.user["is_manager"] or self.user["is_admin"]):
                show_error(self, "Доступ", "Нужны права менеджера")
                return
            try:
                with get_session() as session:
                    rev = session.get(Review, row_id)
                    if rev:
                        rev.status = "approved"
                        log_action(session, self.user["id"], "approve",
                                   "review", row_id)
                        session.commit()
                show_toast(self, "Отзыв одобрен")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        if not self.user["can_edit"]:
            show_error(self, "Доступ запрещён", "Недостаточно прав")
            return

        # Блюда — редактирование
        if mode == "dishes":
            self._edit_dish_id = row_id
            self._fill_dish_form(row_id)
            self._goto(P_CREATE_DISH)
            return

        # Заведения
        if mode == "est":
            self._edit_est_id = row_id
            self._fill_est_form(row_id)
            self._goto(P_CREATE_EST)
            return

        show_info(self, "Редактирование",
                  "Выберите нужный раздел:\n"
                  "• Заведения — правка заведения\n"
                  "• Блюда — правка блюда\n"
                  "• МК — смена статуса (кнопка «Редактировать»)")

    def _delete_selected_est(self):
        mode = getattr(self, "_catalog_mode", "est")
        row_id = self._get_selected_est_id()
        if row_id is None:
            show_info(self, "Внимание", "Выберите строку")
            return

        # Отзывы → отклонить
        if mode == "reviews":
            if not (self.user["is_manager"] or self.user["is_admin"]):
                show_error(self, "Доступ", "Нужны права менеджера")
                return
            try:
                with get_session() as session:
                    rev = session.get(Review, row_id)
                    if rev:
                        rev.status = "rejected"
                        log_action(session, self.user["id"], "reject", "review", row_id)
                        session.commit()
                show_toast(self, "Отзыв отклонён")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # МК → отмена
        if mode == "mc":
            if not self.user["can_edit"]:
                return
            if not show_confirm(self, "Отмена МК", "Пометить мастер-класс как отменённый?"):
                return
            try:
                with get_session() as session:
                    mc = session.get(MasterClass, row_id)
                    if mc:
                        old = mc.status
                        mc.status = "cancelled"
                        log_action(session, self.user["id"], "status_change",
                                   "master_class", row_id,
                                   old_values={"status": old},
                                   new_values={"status": "cancelled"})
                        session.commit()
                show_toast(self, "МК отменён")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # Блюда — мягкое удаление
        if mode == "dishes":
            if not self.user["can_edit"]:
                return
            if not show_confirm(self, "Удаление", "Мягко удалить блюдо?"):
                return
            try:
                with get_session() as session:
                    d = session.get(Dish, row_id)
                    if d:
                        d.deleted_at = datetime.utcnow()
                        log_action(session, self.user["id"], "soft_delete", "dish", row_id)
                        session.commit()
                show_toast(self, "Блюдо удалено")
                self._load_catalog()
            except Exception as e:
                show_error(self, "Ошибка", str(e))
            return

        # Заведения — мягкое удаление
        if mode != "est":
            return
        if not self.user["can_edit"]:
            show_error(self, "Доступ запрещён", "Недостаточно прав")
            return
        if not show_confirm(self, "Удаление", "Мягко удалить выбранное заведение?"):
            return
        try:
            with get_session() as session:
                est = session.get(Establishment, row_id)
                if est:
                    est.deleted_at = datetime.utcnow()
                    log_action(session, self.user["id"], "soft_delete",
                               "establishment", row_id,
                               old_values={"name": est.name})
                    session.commit()
            show_toast(self, "Заведение удалено (в корзине)")
            self._load_catalog()
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    # ─── Форма заведения (создание / редактирование) ─────────
    def _bind_est_form(self):
        save = find(self, "pageCreateEstSaveBtn")
        if save:
            save.clicked.connect(self._save_establishment)
        cancel = find(self, "pageCreateEstCancelBtn")
        if cancel:
            cancel.clicked.connect(lambda: self._goto(P_CATALOG))

    def _clear_est_form(self):
        for name in ("estNameEdit", "estAddrEdit", "estPhoneEdit",
                     "estDescEdit", "estLatEdit", "estLonEdit"):
            set_text(find(self, name), "")
        combo = find(self, "estTypeCombo")
        if combo and hasattr(combo, "setCurrentIndex"):
            combo.setCurrentIndex(0)

    def _fill_est_form(self, est_id: int):
        try:
            with get_session() as session:
                est = session.get(Establishment, est_id)
                if not est:
                    return
                data = {
                    "name": est.name,
                    "address": est.address,
                    "phone": est.phone or "",
                    "desc": est.description or "",
                    "lat": str(est.latitude) if est.latitude else "",
                    "lon": str(est.longitude) if est.longitude else "",
                    "type": est.type,
                }
            set_text(find(self, "estNameEdit"), data["name"])
            set_text(find(self, "estAddrEdit"), data["address"])
            set_text(find(self, "estPhoneEdit"), data["phone"])
            set_text(find(self, "estDescEdit"), data["desc"])
            set_text(find(self, "estLatEdit"), data["lat"])
            set_text(find(self, "estLonEdit"), data["lon"])
            combo = find(self, "estTypeCombo")
            if combo and hasattr(combo, "findText"):
                idx = combo.findText(data["type"])
                if idx >= 0:
                    combo.setCurrentIndex(idx)
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    def _save_establishment(self):
        if not self.user["can_edit"]:
            show_error(self, "Доступ запрещён", "Недостаточно прав")
            return
        name = get_text(find(self, "estNameEdit"))
        address = get_text(find(self, "estAddrEdit"))
        if not name or not address:
            show_error(self, "Ошибка", "Название и адрес обязательны")
            return

        est_type = "кафе"
        combo = find(self, "estTypeCombo")
        if combo and hasattr(combo, "currentText"):
            est_type = combo.currentText() or "кафе"

        phone = get_text(find(self, "estPhoneEdit"))
        desc = get_text(find(self, "estDescEdit"))
        lat = lon = None
        try:
            lat_s = get_text(find(self, "estLatEdit"))
            lon_s = get_text(find(self, "estLonEdit"))
            if lat_s:
                lat = Decimal(lat_s.replace(",", "."))
            if lon_s:
                lon = Decimal(lon_s.replace(",", "."))
        except InvalidOperation:
            show_error(self, "Ошибка", "Неверный формат координат")
            return

        try:
            with get_session() as session:
                if self._edit_est_id:
                    est = session.get(Establishment, self._edit_est_id)
                    if not est:
                        show_error(self, "Ошибка", "Заведение не найдено")
                        return
                    old = {"name": est.name, "address": est.address}
                    est.name = name
                    est.address = address
                    est.type = est_type
                    est.phone = phone or None
                    est.description = desc or None
                    est.latitude = lat
                    est.longitude = lon
                    action = "update"
                    msg = "Заведение обновлено"
                else:
                    est = Establishment(
                        name=name, address=address, type=est_type,
                        phone=phone or None, description=desc or None,
                        latitude=lat, longitude=lon,
                        status="published",
                        created_by=self.user["id"],
                    )
                    session.add(est)
                    session.flush()
                    old = None
                    action = "create"
                    msg = "Заведение создано"

                log_action(session, self.user["id"], action, "establishment",
                           est.id, old_values=old,
                           new_values={"name": name, "address": address, "type": est_type})
                session.commit()
                self._edit_est_id = None
            show_toast(self, msg)
            self._goto(P_CATALOG)
        except Exception as e:
            show_error(self, "Ошибка сохранения", str(e))
            traceback.print_exc()

    # ─── Форма блюда ─────────────────────────────────────────
    def _bind_dish_form(self):
        save = find(self, "pageCreateDishSaveBtn")
        if save:
            save.clicked.connect(self._save_dish)
        cancel = find(self, "pageCreateDishCancelBtn")
        if cancel:
            cancel.clicked.connect(lambda: self._goto(P_CATALOG))

    def _prepare_dish_form(self):
        """Заполняет комбобокс заведений + кнопка фото."""
        from PySide6.QtWidgets import QPushButton, QLabel
        if not getattr(self, "_edit_dish_id", None):
            set_text(find(self, "dishNameEdit"), "")
            set_text(find(self, "dishDescEdit"), "")
        self._dish_photo_path = None
        combo = find(self, "dishEstCombo")
        if combo is not None and hasattr(combo, "clear"):
            combo.clear()
            try:
                with get_session() as session:
                    ests = session.scalars(
                        select(Establishment)
                        .where(Establishment.deleted_at.is_(None))
                        .order_by(Establishment.name)
                    ).all()
                for e in ests:
                    combo.addItem(e.name, e.id)
                # если выбрано заведение — подставить его
                if self._selected_est_id:
                    for i in range(combo.count()):
                        if combo.itemData(i) == self._selected_est_id:
                            combo.setCurrentIndex(i)
                            break
            except Exception as e:
                show_error(self, "Ошибка", str(e))

        # кнопка выбора фото (один раз)
        page = find(self, "pageCreateDish")
        if page and not find(self, "dishPhotoBtn"):
            form = find(self, "pageCreateDishForm")
            lay = form.layout() if form else page.layout()
            if lay is not None:
                btn = QPushButton("📷 Выбрать фото блюда…")
                btn.setObjectName("dishPhotoBtn")
                btn.clicked.connect(self._pick_dish_photo)
                lbl = QLabel("Фото не выбрано")
                lbl.setObjectName("dishPhotoLabel")
                lay.insertWidget(max(0, lay.count() - 1), btn)
                lay.insertWidget(max(0, lay.count() - 1), lbl)


    def _fill_dish_form(self, dish_id: int):
        """Заполнить форму блюда для редактирования."""
        self._prepare_dish_form()
        try:
            with get_session() as session:
                d = session.get(Dish, dish_id)
                if not d:
                    return
                data = {
                    "name": d.name,
                    "category": d.category,
                    "desc": d.description or "",
                    "est_id": d.establishment_id,
                }
            set_text(find(self, "dishNameEdit"), data["name"])
            set_text(find(self, "dishDescEdit"), data["desc"])
            cat = find(self, "dishCatCombo")
            if cat and hasattr(cat, "findText"):
                idx = cat.findText(data["category"])
                if idx >= 0:
                    cat.setCurrentIndex(idx)
            combo = find(self, "dishEstCombo")
            if combo:
                for i in range(combo.count()):
                    if combo.itemData(i) == data["est_id"]:
                        combo.setCurrentIndex(i)
                        break
            self._edit_dish_id = dish_id
            show_toast(self, f"Редактирование блюда #{dish_id}")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _save_dish(self):
        if not self.user["can_edit"]:
            show_error(self, "Доступ запрещён", "Недостаточно прав")
            return
        name = get_text(find(self, "dishNameEdit"))
        if not name:
            show_error(self, "Ошибка", "Укажите название блюда")
            return

        combo = find(self, "dishEstCombo")
        if combo is None or not hasattr(combo, "currentData"):
            show_error(self, "Ошибка", "Не найден список заведений")
            return
        est_id = combo.currentData()
        if not est_id:
            show_error(self, "Ошибка", "Выберите заведение")
            return

        category = "основное"
        cat_combo = find(self, "dishCatCombo")
        if cat_combo and hasattr(cat_combo, "currentText"):
            category = cat_combo.currentText() or "основное"

        desc = get_text(find(self, "dishDescEdit"))

        try:
            dish_id = getattr(self, "_edit_dish_id", None)
            with get_session() as session:
                if dish_id:
                    dish = session.get(Dish, dish_id)
                    if not dish:
                        show_error(self, "Ошибка", "Блюдо не найдено")
                        return
                    dish.name = name
                    dish.category = category
                    dish.description = desc or None
                    dish.establishment_id = est_id
                    log_action(session, self.user["id"], "update", "dish", dish.id,
                               new_values={"name": name})
                    session.commit()
                    msg = f"Блюдо «{name}» обновлено"
                else:
                    dish = Dish(
                        name=name,
                        category=category,
                        description=desc or None,
                        establishment_id=est_id,
                        is_traditional=True,
                        status="published",
                        created_by=self.user["id"],
                    )
                    session.add(dish)
                    session.flush()
                    dish_id = dish.id
                    log_action(session, self.user["id"], "create", "dish", dish.id,
                               new_values={"name": name, "establishment_id": est_id})
                    session.commit()
                    msg = f"Блюдо «{name}» добавлено"
            photo = getattr(self, "_dish_photo_path", None)
            if photo and dish_id:
                self._store_dish_photo(dish_id, photo)
            self._edit_dish_id = None
            show_toast(self, msg)
            self._selected_est_id = est_id
            self._show_list("dishes")
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    def _pick_dish_photo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Фото блюда", "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not path:
            return
        self._dish_photo_path = path
        lbl = find(self, "dishPhotoLabel")
        if lbl:
            set_text(lbl, Path(path).name)

    def _store_dish_photo(self, dish_id: int, src_path: str):
        import shutil
        dest_dir = ROOT / "data" / "images" / "dishes"
        dest_dir.mkdir(parents=True, exist_ok=True)
        ext = Path(src_path).suffix.lower() or ".jpg"
        dest = dest_dir / f"{dish_id}{ext}"
        # удалить старые
        for old in dest_dir.glob(f"{dish_id}.*"):
            try:
                old.unlink()
            except Exception:
                pass
        shutil.copy2(src_path, dest)
        return dest

    def _dish_photo_path_for(self, dish_id: int) -> Path | None:
        dest_dir = ROOT / "data" / "images" / "dishes"
        if not dest_dir.exists():
            return None
        for p in dest_dir.glob(f"{dish_id}.*"):
            return p
        return None

    # ─── Рецепты ─────────────────────────────────────────────
    def _bind_recipe_form(self):
        if find(self, "pageCreateRecipeSaveBtn"):
            find(self, "pageCreateRecipeSaveBtn").clicked.connect(self._save_recipe)
        if find(self, "pageCreateRecipeCancelBtn"):
            find(self, "pageCreateRecipeCancelBtn").clicked.connect(lambda: self._goto(P_CATALOG))

    def _prepare_recipe_form(self):
        combo = find(self, "recipeDishCombo")
        if combo is None or not hasattr(combo, "clear"):
            return
        combo.clear()
        try:
            with get_session() as session:
                dishes = session.scalars(
                    select(Dish).where(Dish.deleted_at.is_(None)).order_by(Dish.name)
                ).all()
            for d in dishes:
                combo.addItem(d.name, d.id)
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _save_recipe(self):
        if not self.user["can_edit"]:
            show_error(self, "Доступ", "Недостаточно прав")
            return
        combo = find(self, "recipeDishCombo")
        if not combo or not hasattr(combo, "currentData"):
            show_error(self, "Ошибка", "Нет списка блюд")
            return
        dish_id = combo.currentData()
        if not dish_id:
            show_error(self, "Ошибка", "Выберите блюдо")
            return
        steps = get_text(find(self, "recipeStepsEdit"))
        ingredients = get_text(find(self, "recipeIngEdit"))
        if not steps:
            show_error(self, "Ошибка", "Укажите шаги приготовления")
            return
        difficulty = "средняя"
        diff = find(self, "recipeDiffCombo")
        if diff and hasattr(diff, "currentText"):
            difficulty = diff.currentText() or "средняя"
        time_min = 60
        spin = find(self, "recipeTimeSpin")
        if spin and hasattr(spin, "value"):
            time_min = int(spin.value())
        try:
            with get_session() as session:
                recipe = Recipe(
                    dish_id=dish_id, cooking_steps=steps,
                    difficulty=difficulty, cooking_time_min=time_min,
                    ingredients=ingredients or None, created_by=self.user["id"],
                )
                session.add(recipe)
                session.flush()
                log_action(session, self.user["id"], "create", "recipe", recipe.id,
                           new_values={"dish_id": dish_id, "difficulty": difficulty})
                session.commit()
            show_toast(self, "Рецепт сохранён")
            set_text(find(self, "recipeStepsEdit"), "")
            set_text(find(self, "recipeIngEdit"), "")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    # ─── Мастер-классы ───────────────────────────────────────
    def _bind_mc_form(self):
        if find(self, "pageCreateMcSaveBtn"):
            find(self, "pageCreateMcSaveBtn").clicked.connect(self._save_mc)
        if find(self, "pageCreateMcCancelBtn"):
            find(self, "pageCreateMcCancelBtn").clicked.connect(lambda: self._goto(P_CATALOG))

    def _prepare_mc_form(self):
        combo = find(self, "mcEstCombo")
        if combo is None or not hasattr(combo, "clear"):
            return
        combo.clear()
        try:
            with get_session() as session:
                ests = session.scalars(
                    select(Establishment).where(Establishment.deleted_at.is_(None))
                    .order_by(Establishment.name)
                ).all()
            for e in ests:
                combo.addItem(e.name, e.id)
        except Exception as e:
            show_error(self, "Ошибка", str(e))
        date_edit = find(self, "mcDateEdit")
        if date_edit and hasattr(date_edit, "setDateTime"):
            from PySide6.QtCore import QDateTime
            date_edit.setDateTime(QDateTime.currentDateTime().addDays(1))

    def _save_mc(self):
        if not self.user["can_edit"]:
            show_error(self, "Доступ", "Недостаточно прав")
            return
        name = get_text(find(self, "mcNameEdit"))
        host = get_text(find(self, "mcHostEdit"))
        if not name or not host:
            show_error(self, "Ошибка", "Укажите название и ведущего")
            return
        combo = find(self, "mcEstCombo")
        if not combo or not hasattr(combo, "currentData"):
            show_error(self, "Ошибка", "Нет списка заведений")
            return
        est_id = combo.currentData()
        if not est_id:
            show_error(self, "Ошибка", "Выберите заведение")
            return
        status = "new"
        st = find(self, "mcStatusCombo")
        if st and hasattr(st, "currentText"):
            raw = (st.currentText() or "new").lower()
            mapping = {
                "новый": "new", "new": "new",
                "в работе": "in_progress", "in_progress": "in_progress",
                "завершён": "completed", "completed": "completed",
                "отменён": "cancelled", "cancelled": "cancelled",
            }
            status = mapping.get(raw, "new")
        duration = 90
        spin = find(self, "mcDurSpin")
        if spin and hasattr(spin, "value"):
            duration = int(spin.value())
        youtube = get_text(find(self, "mcYoutubeEdit"))
        video_id = None
        if "watch?v=" in youtube:
            video_id = youtube.split("watch?v=")[-1][:20]
        elif "youtu.be/" in youtube:
            video_id = youtube.split("youtu.be/")[-1][:20]
        from datetime import datetime as dt
        event_dt = dt.utcnow()
        date_edit = find(self, "mcDateEdit")
        if date_edit:
            if hasattr(date_edit, "dateTime"):
                event_dt = date_edit.dateTime().toPython()
            elif hasattr(date_edit, "date"):
                d = date_edit.date().toPython()
                event_dt = dt(d.year, d.month, d.day, 15, 0)
        try:
            with get_session() as session:
                mc = MasterClass(
                    name=name, event_datetime=event_dt,
                    duration_minutes=duration, host=host,
                    youtube_url=youtube or None, youtube_video_id=video_id,
                    establishment_id=est_id, status=status,
                    created_by=self.user["id"],
                )
                session.add(mc)
                session.flush()
                log_action(session, self.user["id"], "create", "master_class", mc.id,
                           new_values={"name": name, "status": status})
                session.commit()
            show_toast(self, f"Мастер-класс «{name}» создан ({status})")
            # Открыть видео, если указано
            if youtube:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                if show_confirm(self, "Видео", "Открыть видео мастер-класса в браузере?"):
                    QDesktopServices.openUrl(QUrl(youtube))
            set_text(find(self, "mcNameEdit"), "")
            set_text(find(self, "mcHostEdit"), "")
            set_text(find(self, "mcYoutubeEdit"), "")
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    # ─── Отзывы ──────────────────────────────────────────────
    def _bind_review_form(self):
        if find(self, "reviewSendBtn"):
            find(self, "reviewSendBtn").clicked.connect(self._save_review)
        if find(self, "reviewCancelBtn"):
            find(self, "reviewCancelBtn").clicked.connect(lambda: self._goto(P_CATALOG))

    def _prepare_review_form(self):
        label = find(self, "reviewEstLabel")
        if self._selected_est_id:
            try:
                with get_session() as session:
                    est = session.get(Establishment, self._selected_est_id)
                if est and label:
                    set_text(label, f"Заведение: {est.name}")
            except Exception:
                pass
        else:
            if label:
                set_text(label, "Сначала выберите заведение в каталоге")

    def _save_review(self):
        if self.user["role_code"] == "guest":
            show_error(self, "Доступ", "Войдите, чтобы оставить отзыв")
            return
        if not self._selected_est_id:
            show_error(self, "Ошибка", "Выберите заведение в каталоге")
            return
        text = get_text(find(self, "reviewTextEdit"))
        if len(text) < 5:
            show_error(self, "Ошибка", "Текст отзыва слишком короткий")
            return
        rating = 5
        spin = find(self, "ratingSpin")
        if spin and hasattr(spin, "value"):
            rating = max(1, min(5, int(spin.value())))
        from datetime import date as date_cls
        try:
            with get_session() as session:
                rev = Review(
                    text=text, rating=rating, review_date=date_cls.today(),
                    author_name=self.user["full_name"],
                    user_id=self.user["id"],
                    establishment_id=self._selected_est_id,
                    status="pending" if not self.user.get("is_manager") else "approved",
                )
                session.add(rev)
                session.flush()
                log_action(session, self.user["id"], "create", "review", rev.id,
                           new_values={"rating": rating})
                session.commit()
            msg = "опубликован" if self.user.get("is_manager") else "на модерации"
            show_toast(self, f"Отзыв {msg}")
            set_text(find(self, "reviewTextEdit"), "")
            self._goto(P_CATALOG)
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    # ─── Пользователи ────────────────────────────────────────
    def _bind_users(self):
        block = find(self, "blockUserBtn")
        if block:
            block.clicked.connect(self._block_selected_user)
        role_btn = find(self, "changeRoleBtn")
        if role_btn:
            # ЛКМ — смена роли; будем также давать сброс пароля через Ctrl+Shift+P
            role_btn.clicked.connect(self._change_user_role)
            role_btn.setToolTip("Сменить роль. Для сброса пароля: выделите пользователя и нажмите Ctrl+Shift+P")
        # Сброс пароля
        QShortcut(QKeySequence("Ctrl+Shift+P"), self, activated=self._change_user_password)

    def _load_users(self):
        if not self.user["is_admin"]:
            return
        table = find(self, "usersTable")
        if table is None:
            return
        try:
            with get_session() as session:
                users = session.scalars(
                    select(User).options(joinedload(User.role))
                    .where(User.deleted_at.is_(None))
                    .order_by(User.id)
                ).all()
            table.setRowCount(0)
            table.setColumnCount(7)
            table.setHorizontalHeaderLabels(
                ["ID", "Логин", "ФИО", "Роль", "Активен", "Заблокирован", "Последний вход"]
            )
            table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            for u in users:
                row = table.rowCount()
                table.insertRow(row)
                vals = [
                    str(u.id), u.login, u.full_name or "",
                    u.role.name if u.role else "",
                    "Да" if u.is_active else "Нет",
                    "Да" if u.is_blocked else "Нет",
                    str(u.last_login_at) if u.last_login_at else "—",
                ]
                for col, v in enumerate(vals):
                    table.setItem(row, col, QTableWidgetItem(v))
            show_toast(self, f"Пользователей: {len(users)} | Ctrl+Shift+P — сменить пароль")
            # двойной клик — смена пароля
            try:
                table.doubleClicked.disconnect()
            except Exception:
                pass
            table.doubleClicked.connect(lambda *_: self._change_user_password())
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _get_selected_user_id(self) -> int | None:
        table = find(self, "usersTable")
        if not table:
            return None
        rows = table.selectionModel().selectedRows()
        if not rows:
            return None
        item = table.item(rows[0].row(), 0)
        try:
            return int(item.text()) if item else None
        except ValueError:
            return None

    def _block_selected_user(self):
        if not self.user["is_admin"]:
            return
        uid = self._get_selected_user_id()
        if uid is None:
            show_info(self, "Внимание", "Выберите пользователя")
            return
        if uid == self.user["id"]:
            show_error(self, "Ошибка", "Нельзя заблокировать самого себя")
            return
        try:
            with get_session() as session:
                u = session.get(User, uid)
                if not u:
                    return
                u.is_blocked = not u.is_blocked
                action = "block" if u.is_blocked else "unblock"
                log_action(session, self.user["id"], action, "user", uid)
                session.commit()
                state = "заблокирован" if u.is_blocked else "разблокирован"
            show_toast(self, f"Пользователь {state}")
            self._load_users()
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _change_user_role(self):
        if not self.user["is_admin"]:
            return
        uid = self._get_selected_user_id()
        if uid is None:
            show_info(self, "Внимание", "Выберите пользователя")
            return
        # Простая ротация: user → operator → manager → admin → user
        order = ["user", "operator", "manager", "admin"]
        try:
            with get_session() as session:
                u = session.get(User, uid)
                if not u or not u.role:
                    return
                current = u.role.code
                next_code = order[(order.index(current) + 1) % len(order)] if current in order else "user"
                role = session.scalars(select(Role).where(Role.code == next_code)).first()
                if role:
                    old = u.role.code
                    u.role_id = role.id
                    log_action(session, self.user["id"], "change_role", "user", uid,
                               old_values={"role": old}, new_values={"role": next_code})
                    session.commit()
            show_toast(self, f"Роль изменена → {next_code}")
            self._load_users()
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _change_user_password(self):
        """Смена пароля выбранного пользователя (админ задаёт новый)."""
        if not self.user.get("is_admin"):
            show_error(self, "Доступ", "Только администратор может менять пароли")
            return
        uid = self._get_selected_user_id()
        if uid is None:
            show_info(self, "Смена пароля", "Выберите пользователя в таблице")
            return
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        try:
            with get_session() as session:
                u = session.get(User, uid)
                login = u.login if u else "?"
        except Exception:
            login = "?"
        pwd, ok = QInputDialog.getText(
            self, "Смена пароля",
            f"Новый пароль для «{login}»:",
            QLineEdit.Password,
        )
        if not ok:
            return
        pwd = (pwd or "").strip()
        if len(pwd) < 4:
            show_error(self, "Пароль", "Минимум 4 символа")
            return
        pwd2, ok2 = QInputDialog.getText(
            self, "Смена пароля", "Повторите пароль:", QLineEdit.Password
        )
        if not ok2 or pwd2 != pwd:
            show_error(self, "Пароль", "Пароли не совпадают")
            return
        try:
            from app.services.auth import hash_password
            with get_session() as session:
                u = session.get(User, uid)
                if not u:
                    return
                u.password_hash = hash_password(pwd)
                log_action(session, self.user["id"], "change_password", "user", uid,
                           new_values={"login": u.login})
                session.commit()
                login = u.login
            show_info(self, "Готово", f"Пароль пользователя «{login}» изменён")
            show_toast(self, "Пароль обновлён")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _reset_user_password(self):
        """Совместимость со старыми вызовами."""
        self._change_user_password()

    # ─── Журнал аудита ───────────────────────────────────────
    def _bind_audit(self):
        apply_btn = find(self, "auditApplyBtn")
        if apply_btn:
            apply_btn.clicked.connect(self._load_audit)
        export_btn = find(self, "auditExportBtn")
        if export_btn:
            export_btn.clicked.connect(self._export_audit)

    def _load_audit(self):
        if not self.user["is_admin"]:
            return
        table = find(self, "auditTable")
        if table is None:
            return
        try:
            with get_session() as session:
                stmt = (
                    select(AuditLog)
                    .order_by(AuditLog.created_at.desc())
                    .limit(200)
                )
                logs = session.scalars(stmt).all()
            table.setRowCount(0)
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels(
                ["ID", "User ID", "Действие", "Сущность", "ID сущности", "Время"]
            )
            table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            for log in logs:
                row = table.rowCount()
                table.insertRow(row)
                vals = [
                    str(log.id), str(log.user_id or "—"), log.action,
                    log.entity_type or "—", str(log.entity_id or "—"),
                    str(log.created_at),
                ]
                for col, v in enumerate(vals):
                    table.setItem(row, col, QTableWidgetItem(v))
            show_toast(self, f"Записей аудита: {len(logs)}")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    def _export_audit(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт журнала аудита", "audit_log.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            with get_session() as session:
                logs = session.scalars(
                    select(AuditLog).order_by(AuditLog.created_at.desc()).limit(1000)
                ).all()
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["id", "user_id", "action", "entity_type", "entity_id", "created_at"])
                for log in logs:
                    w.writerow([log.id, log.user_id, log.action,
                                log.entity_type, log.entity_id, log.created_at])
            show_info(self, "Экспорт", f"Сохранено {len(logs)} записей:\n{path}")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    # ─── Импорт / Экспорт ────────────────────────────────────
    def _bind_import_export(self):
        imp = find(self, "importBtn")
        if imp:
            imp.clicked.connect(self._do_import)
        choose = find(self, "chooseFileBtn")
        if choose:
            choose.clicked.connect(self._choose_import_file)
        exp = find(self, "exportBtn")
        if exp:
            exp.clicked.connect(self._do_export)
        self._import_path: str | None = None

    def _choose_import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Файл для импорта", "",
            "Таблицы (*.csv *.xlsx);;CSV (*.csv);;Excel (*.xlsx);;All (*.*)"
        )
        if path:
            self._import_path = path
            show_toast(self, f"Файл: {Path(path).name}")

    def _read_import_rows(self, path: str) -> list:
        p = Path(path)
        if p.suffix.lower() == ".xlsx":
            try:
                import openpyxl
            except ImportError:
                raise RuntimeError("pip install openpyxl")
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            ws = wb.active
            it = ws.iter_rows(values_only=True)
            headers = [str(h or "").strip() for h in next(it)]
            result = []
            for row in it:
                d = {}
                for i, h in enumerate(headers):
                    if h:
                        d[h] = row[i] if i < len(row) else None
                result.append(d)
            return result
        with open(path, encoding="utf-8-sig") as f:
            sample = f.read(2048)
            f.seek(0)
            delim = ";" if sample.count(";") >= sample.count(",") else ","
            return list(csv.DictReader(f, delimiter=delim))

    def _do_import(self):
        if not (self.user["is_manager"] or self.user["is_admin"]):
            show_error(self, "Доступ", "Недостаточно прав")
            return

        def run_import(mapped_rows: list) -> tuple:
            created, errors = 0, []
            with get_session() as session:
                for i, row in enumerate(mapped_rows, start=1):
                    try:
                        name = str(row.get("name") or "").strip()
                        address = str(row.get("address") or "").strip()
                        if not name or not address:
                            errors.append(f"Строка {i}: пустое имя/адрес")
                            continue
                        lat = lon = None
                        try:
                            if row.get("latitude"):
                                lat = Decimal(str(row["latitude"]).replace(",", "."))
                            if row.get("longitude"):
                                lon = Decimal(str(row["longitude"]).replace(",", "."))
                        except Exception:
                            pass
                        est = Establishment(
                            name=name,
                            address=address,
                            type=str(row.get("type") or "кафе").strip(),
                            phone=(str(row.get("phone") or "").strip() or None),
                            description=(str(row.get("description") or "").strip() or None),
                            latitude=lat,
                            longitude=lon,
                            status="published",
                            created_by=self.user["id"],
                        )
                        session.add(est)
                        created += 1
                    except Exception as ex:
                        errors.append(f"Строка {i}: {ex}")
                log_action(session, self.user["id"], "import", "establishment",
                           new_values={"count": created})
                session.commit()
            notify_ui("Импорт", f"Создано записей: {created}")
            notify_log_add("Импорт", f"Создано {created}, ошибок {len(errors)}")
            self._load_catalog()
            return created, errors

        wiz = ImportWizard(self, run_import)
        wiz.exec()


    def _do_export(self):
        fmt = "csv"
        combo = find(self, "exportFormatCombo")
        if combo and hasattr(combo, "currentText"):
            t = (combo.currentText() or "").lower()
            if "xlsx" in t or "excel" in t:
                fmt = "xlsx"
            elif "pdf" in t:
                fmt = "pdf"
        filters = {
            "xlsx": ("Excel (*.xlsx)", "establishments.xlsx"),
            "pdf": ("PDF (*.pdf)", "establishments.pdf"),
            "csv": ("CSV (*.csv)", "establishments.csv"),
        }
        filter_str, default = filters.get(fmt, filters["csv"])
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт заведений", default, filter_str)
        if not path:
            return
        try:
            with get_session() as session:
                rows = session.scalars(
                    select(Establishment)
                    .where(Establishment.deleted_at.is_(None))
                    .order_by(Establishment.name)
                ).all()
            headers = ["id", "name", "type", "address", "phone", "latitude",
                       "longitude", "status", "description"]
            data = [[
                r.id, r.name, r.type, r.address, r.phone or "",
                float(r.latitude) if r.latitude else "",
                float(r.longitude) if r.longitude else "",
                r.status, (r.description or "").replace("\n", " "),
            ] for r in rows]
            if fmt == "xlsx":
                try:
                    import openpyxl
                except ImportError:
                    show_error(self, "Ошибка", "pip install openpyxl")
                    return
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "Заведения"
                ws.append(headers)
                for row in data:
                    ws.append(row)
                wb.save(path)
            elif fmt == "pdf":
                try:
                    from reportlab.lib.pagesizes import A4
                    from reportlab.pdfgen import canvas
                    from reportlab.lib.units import mm
                    from reportlab.pdfbase import pdfmetrics
                    from reportlab.pdfbase.ttfonts import TTFont
                except ImportError:
                    show_error(self, "Ошибка", "pip install reportlab")
                    return
                c = canvas.Canvas(path, pagesize=A4)
                w, h = A4
                y = h - 20 * mm
                c.setFont("Helvetica-Bold", 14)
                c.drawString(20 * mm, y, "Gastronomiya Komi — Establishments")
                y -= 10 * mm
                c.setFont("Helvetica", 9)
                for r in rows:
                    line = f"{r.id}. {r.name} | {r.type} | {r.address}"
                    if y < 20 * mm:
                        c.showPage()
                        y = h - 20 * mm
                        c.setFont("Helvetica", 9)
                    # reportlab default fonts don't support Cyrillic well —
                    # write transliterated/escaped safely
                    try:
                        c.drawString(20 * mm, y, line)
                    except Exception:
                        c.drawString(20 * mm, y, line.encode("ascii", "replace").decode())
                    y -= 6 * mm
                c.save()
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f, delimiter=";")
                    w.writerow(headers)
                    w.writerows(data)
            with get_session() as session:
                log_action(session, self.user["id"], "export", "establishment",
                           new_values={"count": len(rows), "file": path, "format": fmt})
                session.commit()
            show_info(self, "Экспорт", f"Сохранено {len(rows)} записей:\n{path}")
        except Exception as e:
            show_error(self, "Ошибка", str(e))
            traceback.print_exc()

    # ─── Синхронизация / Кеш ─────────────────────────────────
    def _bind_sync(self):
        btn = find(self, "syncNowBtn")
        if btn:
            btn.clicked.connect(self._do_sync)
        clear = find(self, "clearCacheBtn")
        if clear:
            clear.clicked.connect(self._clear_cache)

    def _do_sync(self):
        try:
            with get_session() as session:
                data = search_places(session, "кафе", "Сыктывкар")
                source = data.get("_source", "?")
                items = data.get("result", {}).get("items", [])
                count = len(items)
                # OSM + YouTube моки в кеш
                from app.services.cache_service import mock_osm_geocode, mock_youtube_search, get_cached, set_cache
                if get_cached(session, "osm", "geocode:сыктывкар") is None:
                    set_cache(session, "osm", "geocode:сыктывкар", mock_osm_geocode("Сыктывкар"))
                if get_cached(session, "youtube", "search:шаниги") is None:
                    set_cache(session, "youtube", "search:шаниги", mock_youtube_search("шаниги коми"))
                session.commit()
            # очередь offline
            queue_info = ""
            try:
                from app.models import SyncQueue
                with get_session() as session:
                    pending = session.scalar(
                        select(func.count()).select_from(SyncQueue).where(SyncQueue.status == "pending")
                    ) or 0
                queue_info = f"\nОчередь offline: {pending} ожидают"
            except Exception:
                queue_info = ""
            msg = (
                f"2GIS: источник = {source}\n"
                f"Найдено объектов: {count}\n"
                f"OSM + YouTube кеш обновлены"
                f"{queue_info}"
            )
            set_text(find(self, "syncStatusLabel"), f"2GIS [{source}] объектов: {count}")
            notify_ui("Синхронизация", f"2GIS ({source}): {count} объектов")
            show_info(self, "Синхронизация", msg)
        except Exception as e:
            show_error(self, "Ошибка", str(e))


    def _clear_cache(self):
        if not (self.user["is_manager"] or self.user["is_admin"]):
            return
        try:
            with get_session() as session:
                n = invalidate(session)
                session.commit()
            show_toast(self, f"Кеш очищен ({n} записей)")
        except Exception as e:
            show_error(self, "Ошибка", str(e))

    # ─── Настройки / Дашборд / Backup / Тема ─────────────────
    def _bind_settings(self):
        save = find(self, "saveApiBtn") or find(self, "saveCacheBtn")
        if save:
            save.clicked.connect(self._toggle_theme)
            save.setText("Тема светлая/тёмная")
        # clearCache уже в sync; для 2FA — Ctrl+2
        QShortcut(QKeySequence("Ctrl+2"), self, activated=self._setup_2fa)

        if find(self, "clearCacheBtn"):
            pass
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self._backup_database)

    def _apply_dark_theme(self):
        """Классическая тёмная тема (серая, без синего акцента)."""
        from PySide6.QtGui import QPalette, QColor
        app = QApplication.instance()
        app.setStyle("Fusion")
        pal = QPalette()
        bg = QColor(45, 45, 45)
        base = QColor(35, 35, 35)
        alt = QColor(55, 55, 55)
        text = QColor(230, 230, 230)
        btn = QColor(60, 60, 60)
        mid = QColor(90, 90, 90)
        pal.setColor(QPalette.Window, bg)
        pal.setColor(QPalette.WindowText, text)
        pal.setColor(QPalette.Base, base)
        pal.setColor(QPalette.AlternateBase, alt)
        pal.setColor(QPalette.Text, text)
        pal.setColor(QPalette.Button, btn)
        pal.setColor(QPalette.ButtonText, text)
        pal.setColor(QPalette.ToolTipBase, QColor(50, 50, 50))
        pal.setColor(QPalette.ToolTipText, text)
        pal.setColor(QPalette.Highlight, QColor(80, 80, 80))
        pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
        pal.setColor(QPalette.PlaceholderText, QColor(150, 150, 150))
        app.setPalette(pal)
        app.setStyleSheet("""
            QWidget { background-color: #2D2D2D; color: #E6E6E6; font-size: 13px; }
            QMainWindow, QDialog { background-color: #2D2D2D; }
            QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {
                background-color: #232323; color: #E6E6E6;
                border: 1px solid #555555; border-radius: 6px; padding: 6px;
            }
            QPushButton {
                background-color: #3C3C3C; color: #E6E6E6;
                border: 1px solid #555555; border-radius: 6px; padding: 8px 14px;
            }
            QPushButton:hover { background-color: #4A4A4A; }
            QPushButton:checked, QPushButton:pressed {
                background-color: #5A5A5A; color: #FFFFFF; border-color: #777777;
            }
            QTableWidget {
                background-color: #232323; color: #E6E6E6; gridline-color: #444444;
                border: 1px solid #444444; border-radius: 6px;
            }
            QHeaderView::section {
                background-color: #3A3A3A; color: #E6E6E6;
                border: none; border-bottom: 1px solid #555555; padding: 8px; font-weight: 600;
            }
            QGroupBox {
                background-color: #2D2D2D; border: 1px solid #555555;
                border-radius: 8px; margin-top: 12px; padding-top: 8px; font-weight: 600;
                color: #E6E6E6;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #E6E6E6; }
            QStatusBar { background: #2D2D2D; color: #AAAAAA; }
            QLabel { color: #E6E6E6; }
            QFrame { color: #E6E6E6; }
            QCheckBox, QRadioButton { color: #E6E6E6; }
            QTabWidget::pane { border: 1px solid #555555; }
            QScrollBar:vertical { background: #2D2D2D; width: 12px; }
            QScrollBar::handle:vertical { background: #555555; border-radius: 4px; }
        """)

    def _apply_light_theme(self):
        """Светлая тема — белый фон, тот же формат элементов."""
        from PySide6.QtGui import QPalette, QColor
        app = QApplication.instance()
        app.setStyle("Fusion")
        pal = QPalette()
        white = QColor(255, 255, 255)
        window = QColor(250, 250, 252)
        text = QColor(25, 25, 25)
        base = QColor(255, 255, 255)
        btn = QColor(245, 245, 247)
        pal.setColor(QPalette.Window, window)
        pal.setColor(QPalette.WindowText, text)
        pal.setColor(QPalette.Base, base)
        pal.setColor(QPalette.AlternateBase, QColor(245, 245, 248))
        pal.setColor(QPalette.Text, text)
        pal.setColor(QPalette.Button, btn)
        pal.setColor(QPalette.ButtonText, text)
        pal.setColor(QPalette.ToolTipBase, white)
        pal.setColor(QPalette.ToolTipText, text)
        pal.setColor(QPalette.Highlight, QColor(90, 90, 90))
        pal.setColor(QPalette.HighlightedText, white)
        pal.setColor(QPalette.PlaceholderText, QColor(140, 140, 140))
        app.setPalette(pal)
        app.setStyleSheet("""
            QWidget { background-color: #FAFAFC; color: #191919; font-size: 13px; }
            QMainWindow, QDialog { background-color: #FFFFFF; }
            QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {
                background-color: #FFFFFF; color: #191919;
                border: 1px solid #D0D5DD; border-radius: 6px; padding: 6px;
            }
            QPushButton {
                background-color: #FFFFFF; color: #191919;
                border: 1px solid #D0D5DD; border-radius: 6px; padding: 8px 14px;
            }
            QPushButton:hover { background-color: #F2F4F7; }
            QPushButton:checked, QPushButton:pressed {
                background-color: #E4E7EC; color: #191919; border-color: #98A2B3;
            }
            QTableWidget {
                background-color: #FFFFFF; color: #191919; gridline-color: #E4E7EC;
                border: 1px solid #E4E7EC; border-radius: 6px;
            }
            QHeaderView::section {
                background-color: #F9FAFB; color: #344054;
                border: none; border-bottom: 1px solid #E4E7EC; padding: 8px; font-weight: 600;
            }
            QGroupBox {
                background-color: #FFFFFF; border: 1px solid #E4E7EC;
                border-radius: 8px; margin-top: 12px; padding-top: 8px; font-weight: 600;
                color: #344054;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #344054; }
            QStatusBar { background: #FFFFFF; color: #667085; }
            QLabel { color: #191919; }
            QFrame { color: #191919; }
            QCheckBox, QRadioButton { color: #191919; }
        """)

    def _toggle_theme(self):
        """Переключение: тёмная (серая) ↔ светлая (белая)."""
        dark = getattr(self, "_dark_theme", False)
        if not dark:
            self._apply_dark_theme()
            self._dark_theme = True
            show_toast(self, "Тема: тёмная")
        else:
            self._apply_light_theme()
            self._dark_theme = False
            show_toast(self, "Тема: светлая")
        try:
            (ROOT / "data" / "ui_prefs.txt").write_text(
                "dark" if self._dark_theme else "light", encoding="utf-8"
            )
        except Exception:
            pass

    def _setup_2fa(self):
        """Включить TOTP 2FA для текущего admin."""
        if not self.user.get("is_admin"):
            show_error(self, "2FA", "Только для администратора")
            return
        try:
            secret, uri = twofa_setup(self.user["login"])
            show_info(
                self, "2FA включена",
                f"Секрет: {secret}\n\n"
                f"Добавьте его в Google Authenticator / Яндекс.Ключ.\n"
                f"URI:\n{uri}\n\n"
                f"При следующем входе потребуется код."
            )
            notify_ui("2FA", "Двухфакторная аутентификация включена")
        except Exception as e:
            show_error(self, "2FA", str(e))


    def _save_settings_and_backup_hint(self):
        self._toggle_theme()

    def _load_settings(self):
        """Дашборд: счётчики сущностей + кеш."""
        try:
            with get_session() as session:
                n_est = session.scalar(
                    select(func.count()).select_from(Establishment).where(
                        Establishment.deleted_at.is_(None))
                ) or 0
                n_dish = session.scalar(
                    select(func.count()).select_from(Dish).where(Dish.deleted_at.is_(None))
                ) or 0
                n_recipe = session.scalar(
                    select(func.count()).select_from(Recipe).where(Recipe.deleted_at.is_(None))
                ) or 0
                n_mc = session.scalar(
                    select(func.count()).select_from(MasterClass).where(
                        MasterClass.deleted_at.is_(None))
                ) or 0
                n_rev = session.scalar(
                    select(func.count()).select_from(Review).where(Review.deleted_at.is_(None))
                ) or 0
                n_pending = session.scalar(
                    select(func.count()).select_from(Review).where(
                        Review.status == "pending", Review.deleted_at.is_(None))
                ) or 0
                n_users = session.scalar(
                    select(func.count()).select_from(User).where(User.deleted_at.is_(None))
                ) or 0
                n_cache = session.scalar(select(func.count()).select_from(ApiCache)) or 0
                n_audit = session.scalar(select(func.count()).select_from(AuditLog)) or 0
                n_trash = session.scalar(
                    select(func.count()).select_from(Establishment).where(
                        Establishment.deleted_at.is_not(None))
                ) or 0

            n_queue = 0
            try:
                n_queue = session.scalar(
                    select(func.count()).select_from(SyncQueue).where(SyncQueue.status == "pending")
                ) or 0
            except Exception:
                pass
            notes = notify_log_read(5)
            notes_s = "\n".join(
                f"  [{n.get('ts','')}] {n.get('title')}: {n.get('message')}" for n in notes
            ) or "  (пусто)"
            chart_path = ROOT / "data" / "dashboard_chart.png"
            try:
                import matplotlib
                matplotlib.use("Agg")
                import matplotlib.pyplot as plt
                labels = ["Est", "Dish", "Recipe", "MC", "Review", "User"]
                vals = [n_est, n_dish, n_recipe, n_mc, n_rev, n_users]
                fig, ax = plt.subplots(figsize=(6, 3))
                ax.bar(labels, vals, color="#4A90D9")
                ax.set_title("Gastronomiya Komi")
                fig.tight_layout()
                fig.savefig(str(chart_path), dpi=100)
                plt.close(fig)
                chart_info = f"График сохранён: {chart_path.name}"
            except Exception as ex:
                chart_info = f"График: {ex}"

            text = (
                f"═══ ДАШБОРД «Гастрономия Коми» ═══\n\n"
                f"Заведения:     {n_est}\n"
                f"Блюда:         {n_dish}\n"
                f"Рецепты:       {n_recipe}\n"
                f"Мастер-классы: {n_mc}\n"
                f"Отзывы:        {n_rev} (модерация: {n_pending})\n"
                f"Пользователи:  {n_users}\n"
                f"Корзина:       {n_trash}\n"
                f"Кеш API:       {n_cache}\n"
                f"Аудит:         {n_audit}\n"
                f"Offline queue: {n_queue} pending\n\n"
                f"{chart_info}\n\n"
                f"Уведомления:\n{notes_s}\n\n"
                f"Ctrl+B backup | Ctrl+L язык | Ctrl+2 2FA | Ctrl+Shift+F фильтр"
            )
            # показываем в любом текстовом поле настроек или MessageBox
            for name in ("importLogEdit", "osmUrlEdit", "ytKeyEdit"):
                w = find(self, name)
                if w and hasattr(w, "setPlainText"):
                    set_text(w, text)
                    break
            else:
                # statusBar + toast
                show_toast(self, f"Заведений {n_est} | Блюд {n_dish} | Отзывов {n_rev}")
            # если есть label статуса синка — используем
            set_text(find(self, "syncStatusLabel"),
                     f"Дашборд: est={n_est} dish={n_dish} mc={n_mc} users={n_users}")
        except Exception as e:
            show_error(self, "Дашборд", str(e))

    def _backup_menu(self):
        """Одно меню backup вместо кучи кнопок."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            show_error(self, "Доступ", "Резервное копирование доступно менеджеру и администратору")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Резервное копирование")
        dlg.resize(360, 280)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Выберите действие:"))
        actions = [
            ("Сохранить копию в файл…", self._backup_database),
            ("Быстрая копия в папку data/backups", lambda: self._auto_backup(False)),
            ("Открыть папку с копиями", self._open_backup_folder),
            ("Включить / выключить автоbackup", self._toggle_auto_backup),
            ("Настроить почту…", self._configure_backup_email),
            ("Копия + отправить на почту", self._backup_and_email),
        ]
        for title, handler in actions:
            btn = QPushButton(title)
            def _make(h=handler, d=dlg):
                def _run():
                    d.accept()
                    h()
                return _run
            btn.clicked.connect(_make())
            lay.addWidget(btn)
        close = QPushButton("Закрыть")
        close.clicked.connect(dlg.reject)
        lay.addWidget(close)
        dlg.exec()

    def _backup_database(self):

        """Ручной backup: выбор файла или папка по умолчанию."""
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            show_error(self, "Доступ", "Нужны права менеджера или администратора")
            return
        default = str(
            backup_service.backup_dir()
            / f"backup_komi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Резервная копия", default, "JSON (*.json)"
        )
        if not path:
            return
        try:
            out = backup_service.write_backup(path)
            with get_session() as session:
                log_action(session, self.user["id"], "backup", "database",
                           new_values={"file": str(out)})
                session.commit()
            show_info(self, "Backup", f"Резервная копия сохранена:\n{out}")
            show_toast(self, "Backup готов")
            notify_ui("Backup", f"Сохранено: {Path(out).name}")
        except Exception as e:
            show_error(self, "Ошибка backup", str(e))
            traceback.print_exc()

    def _auto_backup(self, silent: bool = True):
        """Автокопия в data/backups/ + при настройке почты отправка на email."""
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            return
        prefs = backup_service.load_prefs()
        if not prefs.get("auto_enabled", True) and silent:
            return
        try:
            out = backup_service.write_backup(None)
            with get_session() as session:
                log_action(session, self.user["id"], "auto_backup", "database",
                           new_values={"file": str(out)})
                session.commit()
            msg = f"Автоbackup: {Path(out).name}"
            # Автоматическая отправка на почту
            if prefs.get("email_enabled") and (prefs.get("smtp_user") or "").strip():
                try:
                    mail_msg = backup_service.send_backup_email(out, prefs)
                    msg = f"{msg} | {mail_msg}"
                    logger.info("auto backup emailed: %s", mail_msg)
                except Exception as em:
                    logger.warning("auto email backup failed: %s", em)
                    msg = f"{msg} | почта: ошибка ({em})"
            if not silent:
                show_info(self, "Автоbackup", f"Сохранено:\n{out}\n\n{msg}")
            else:
                show_toast(self, msg)
            logger.info("auto backup -> %s", out)
        except Exception as e:
            logger.warning("auto backup failed: %s", e)

    def _open_backup_folder(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        d = backup_service.backup_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d.resolve())))

    def _toggle_auto_backup(self):
        prefs = backup_service.load_prefs()
        prefs["auto_enabled"] = not prefs.get("auto_enabled", True)
        backup_service.save_prefs(prefs)
        on = prefs["auto_enabled"]
        show_toast(self, f"Автоbackup: {'включён' if on else 'выключен'}")
        self._start_backup_timer()

    def _start_backup_timer(self):
        """Периодический автоbackup."""
        if getattr(self, "_backup_timer", None):
            self._backup_timer.stop()
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            return
        prefs = backup_service.load_prefs()
        if not prefs.get("auto_enabled", True):
            return
        mins = int(prefs.get("interval_min", 60) or 60)
        self._backup_timer = QTimer(self)
        self._backup_timer.setInterval(max(5, mins) * 60 * 1000)
        self._backup_timer.timeout.connect(lambda: self._auto_backup(True))
        self._backup_timer.start()
        logger.info("backup timer every %s min", mins)


    def _configure_backup_email(self):
        """Диалог настройки SMTP для отправки backup на почту."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QDialogButtonBox, QSpinBox, QCheckBox, QLabel
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            show_error(self, "Доступ", "Нужны права менеджера/админа")
            return
        prefs = backup_service.load_prefs()
        dlg = QDialog(self)
        dlg.setWindowTitle("Почта для резервных копий")
        dlg.resize(420, 360)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        host = QLineEdit(prefs.get("smtp_host") or "smtp.yandex.ru")
        port = QSpinBox(); port.setRange(1, 65535); port.setValue(int(prefs.get("smtp_port") or 465))
        user = QLineEdit(prefs.get("smtp_user") or "")
        pwd = QLineEdit(prefs.get("smtp_password") or ""); pwd.setEchoMode(QLineEdit.Password)
        mail_to = QLineEdit(prefs.get("email_to") or "")
        mail_from = QLineEdit(prefs.get("email_from") or "")
        ssl_cb = QCheckBox("SSL (Yandex/Mail.ru: порт 465)"); ssl_cb.setChecked(bool(prefs.get("smtp_ssl", True)))
        en_cb = QCheckBox("Отправлять автоbackup на почту"); en_cb.setChecked(bool(prefs.get("email_enabled", False)))
        form.addRow("SMTP сервер", host)
        form.addRow("Порт", port)
        form.addRow("Логин (почта)", user)
        form.addRow("Пароль приложения", pwd)
        form.addRow("От кого", mail_from)
        form.addRow("Кому", mail_to)
        form.addRow(ssl_cb)
        form.addRow(en_cb)
        lay.addLayout(form)
        hint = QLabel(
            "Yandex: smtp.yandex.ru, 465, SSL.\n"
            "Нужен пароль приложения (не обычный пароль от почты).\n"
            "Gmail: smtp.gmail.com, 465, SSL + пароль приложения."
        )
        hint.setWordWrap(True)
        lay.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        prefs.update({
            "smtp_host": host.text().strip(),
            "smtp_port": port.value(),
            "smtp_user": user.text().strip(),
            "smtp_password": pwd.text(),
            "email_from": mail_from.text().strip() or user.text().strip(),
            "email_to": mail_to.text().strip() or user.text().strip(),
            "smtp_ssl": ssl_cb.isChecked(),
            "email_enabled": en_cb.isChecked(),
            "auto_enabled": True,
        })
        backup_service.save_prefs(prefs)
        self._start_backup_timer()
        # сразу тестовая отправка, если включено
        if en_cb.isChecked() and user.text().strip() and pwd.text():
            try:
                out = backup_service.write_backup(None)
                m = backup_service.send_backup_email(out)
                show_info(self, "Почта", f"Настройки сохранены.\nТестовая копия отправлена.\n{m}")
            except Exception as e:
                show_info(self, "Почта", f"Настройки сохранены, но тест не прошёл:\n{e}\nПроверьте пароль приложения и SSL.")
        else:
            show_info(self, "Почта", "Настройки почты сохранены.")

    def _backup_and_email(self):
        """Создать backup и отправить на почту."""
        if not (self.user.get("is_manager") or self.user.get("is_admin")):
            show_error(self, "Доступ", "Нужны права менеджера/админа")
            return
        try:
            out = backup_service.write_backup(None)
            with get_session() as session:
                log_action(session, self.user["id"], "backup_email", "database",
                           new_values={"file": str(out)})
                session.commit()
            msg = backup_service.send_backup_email(out)
            show_info(self, "Backup + почта", f"Файл:\n{out}\n\n{msg}")
            notify_ui("Backup", msg)
        except Exception as e:
            show_error(self, "Почта / backup", str(e))
            traceback.print_exc()


    def _page_next(self):
        self._page_num = getattr(self, "_page_num", 0) + 1
        self._load_catalog()

    def _page_prev(self):
        self._page_num = max(0, getattr(self, "_page_num", 0) - 1)
        self._load_catalog()

    def _toggle_language(self):
        lang = "en" if get_lang() == "ru" else "ru"
        set_lang(lang)
        # обновить видимые подписи
        set_text(find(self, "catalogTitle"), t("catalog") if self._catalog_mode == "est" else find(self, "catalogTitle").text() if find(self, "catalogTitle") else "")
        se = find(self, "searchEdit")
        if se and hasattr(se, "setPlaceholderText"):
            se.setPlaceholderText(t("search"))
        show_toast(self, f"Language / Язык: {lang.upper()}")
        notify_log_add("Language", lang)
        try:
            (ROOT / "data" / "ui_prefs.txt").write_text(
                ("dark" if getattr(self, "_dark_theme", False) else "light") + f"\n{lang}",
                encoding="utf-8",
            )
        except Exception:
            pass

    def _save_current_filter(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Сохранить фильтр", "Имя фильтра:")
        if not ok or not name.strip():
            return
        data = {
            "query": get_text(find(self, "searchEdit")),
            "type": (find(self, "typeFilter").currentText() if find(self, "typeFilter") else ""),
            "city": (find(self, "cityFilter").currentText() if find(self, "cityFilter") else ""),
            "mode": self._catalog_mode,
        }
        save_filter(name.strip(), data)
        show_toast(self, f"Фильтр «{name}» сохранён")
        notify_log_add("Фильтр", f"Сохранён: {name}")

    def _hotkey_save(self):
        if not self.stack:
            return
        idx = self.stack.currentIndex()
        if idx == P_CREATE_EST:
            self._save_establishment()
        elif idx == P_CREATE_DISH:
            self._save_dish()
        elif idx == P_CREATE_RECIPE:
            self._save_recipe()
        elif idx == P_CREATE_MC:
            self._save_mc()
        elif idx == P_REVIEW:
            self._save_review()
        else:
            show_toast(self, "Ctrl+S — сохранение текущей формы")

    def _focus_search(self):
        self._goto(P_CATALOG)
        edit = find(self, "searchEdit")
        if edit:
            edit.setFocus()
            edit.selectAll()


# ─────────────────────────────────────────────────────────────
# Controller
# ─────────────────────────────────────────────────────────────
class Controller:
    def __init__(self):
        self.login: LoginWindow | None = None
        self.register: RegisterWindow | None = None
        self.main: MainWindow | None = None
        self.current_user: dict | None = None

    def open_login(self):
        self._close()
        self.current_user = None
        self.login = LoginWindow(self)
        self.login.show()

    def open_register(self):
        self._close()
        self.register = RegisterWindow(self)
        self.register.show()

    def open_main(self):
        self._close()
        self.main = MainWindow(self)
        self.main.show()

    def open_main_guest(self):
        self.current_user = {
            "id": None, "login": "guest", "full_name": "Гость",
            "role_code": "guest", "role_name": "Гость",
            "is_admin": False, "can_edit": False, "is_manager": False,
        }
        self.open_main()

    def _close(self):
        for w in (self.login, self.register, self.main):
            if w is not None:
                w.close()
        self.login = self.register = self.main = None


def main():
    logger.info("=== Запуск приложения Гастрономия Коми ===")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Гастрономия Коми")
    app.setOrganizationName("KomiGastronomy")

    try:
        init_db(create_tables=False)
        with get_session() as session:
            ensure_default_admin(session)
        logger.info("MySQL подключён. admin / admin123")
        print("[OK] MySQL подключён. admin / admin123")
    except Exception as e:
        logger.exception("БД недоступна при старте")
        print("[WARN] БД недоступна при старте:", e)

    init_tray(app)
    ctrl = Controller()
    ctrl.open_login()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
