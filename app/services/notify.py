"""Системные уведомления (трей Windows)."""
from __future__ import annotations

_tray = None


def init_tray(app, icon_path=None):
    global _tray
    try:
        from PySide6.QtWidgets import QSystemTrayIcon, QMenu
        from PySide6.QtGui import QIcon, QAction
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon()
        if icon_path:
            tray.setIcon(QIcon(str(icon_path)))
        else:
            # пустая иконка — системная
            from PySide6.QtWidgets import QStyle
            tray.setIcon(app.style().standardIcon(QStyle.SP_ComputerIcon))
        menu = QMenu()
        act = QAction("Гастрономия Коми")
        menu.addAction(act)
        tray.setContextMenu(menu)
        tray.setToolTip("Гастрономия Коми")
        tray.show()
        _tray = tray
        return tray
    except Exception:
        return None


def notify(title: str, message: str, ms: int = 4000):
    global _tray
    if _tray is not None:
        try:
            from PySide6.QtWidgets import QSystemTrayIcon
            _tray.showMessage(title, message, QSystemTrayIcon.Information, ms)
            return
        except Exception:
            pass
    print(f"[NOTIFY] {title}: {message}")
