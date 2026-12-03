"""The four tabs: Status, Devices, Activity, Settings."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.backend import AllowedDevice, LockState, Status, UsbDevice
from ..core.log import export_csv
from . import messages
from .controller import Controller

ICON_DIR = Path(__file__).parent / "resources" / "icons"


def icon(name: str) -> QIcon:
    return QIcon(str(ICON_DIR / f"{name}.svg"))


STATE_ICON = {"unlocked": "unlocked", "storage_locked": "locked", "all_locked": "locked",
              "read_only": "readonly"}
STATE_COLOR = {"unlocked": "#1e8e3e", "storage_locked": "#d93025", "all_locked": "#d93025",
               "read_only": "#e8a200"}
CATEGORY_ICON = {"storage": "storage", "phone": "phone", "input": "input"}


def _big_button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setMinimumHeight(56)
    f = b.font()
    f.setPointSizeF(f.pointSizeF() * 1.35)
    f.setBold(True)
    b.setFont(f)
    return b


# --- Status -------------------------------------------------------------------------


class StatusPage(QWidget):
    toggleRequested = Signal()
    repairRequested = Signal()
    refreshRequested = Signal()

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setSpacing(14)

        self.card = QFrame()
        self.card.setObjectName("statusCard")
        card_lay = QHBoxLayout(self.card)
        card_lay.setContentsMargins(20, 20, 20, 20)
        self.state_icon = QLabel()
        self.state_icon.setFixedSize(96, 96)
        card_lay.addWidget(self.state_icon, 0, Qt.AlignmentFlag.AlignTop)
        text_col = QVBoxLayout()
        self.headline = QLabel()
        hf = QFont(self.headline.font())
        hf.setPointSizeF(hf.pointSizeF() * 1.9)
        hf.setBold(True)
        self.headline.setFont(hf)
        self.headline.setWordWrap(True)
        self.explain = QLabel()
        self.explain.setWordWrap(True)
        ef = self.explain.font()
        ef.setPointSizeF(ef.pointSizeF() * 1.1)
        self.explain.setFont(ef)
        text_col.addWidget(self.headline)
        text_col.addWidget(self.explain)
        text_col.addStretch()
        card_lay.addLayout(text_col, 1)
        lay.addWidget(self.card)

        self.toggle = _big_button("")
        self.toggle.clicked.connect(self.toggleRequested)
        lay.addWidget(self.toggle)

        row = QHBoxLayout()
        self.mode_label = QLabel()
        self.mode_label.setWordWrap(True)
        row.addWidget(self.mode_label, 1)
        self.repair = QPushButton(self.tr("Repair lock"))
        self.repair.clicked.connect(self.repairRequested)
        row.addWidget(self.repair)
        self.check = QPushButton(self.tr("Check again"))
        self.check.clicked.connect(self.refreshRequested)
        row.addWidget(self.check)
        lay.addLayout(row)

        self.busy_label = QLabel(self.tr("Working… If a permission prompt appears, approve it."))
        self.busy_label.setVisible(False)
        lay.addWidget(self.busy_label)

        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.warnings)

        self.details = QGroupBox(self.tr("Technical details"))
        self.details.setCheckable(True)
        self.details.setChecked(False)
        dl = QVBoxLayout(self.details)
        self.mech_label = QLabel()
        self.mech_label.setWordWrap(True)
        self.mech_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dl.addWidget(self.mech_label)
        self.details.toggled.connect(self.mech_label.setVisible)
        self.mech_label.setVisible(False)
        lay.addWidget(self.details)
        lay.addStretch()

    def update_status(self, st: Status, mode: str, busy: bool) -> None:
        s = st.state.value
        color = STATE_COLOR.get(s, "#888888")
        self.state_icon.setPixmap(icon(STATE_ICON.get(s, "app")).pixmap(QSize(96, 96)))
        self.state_icon.setAccessibleName(messages.state_headline(s))
        self.headline.setText(messages.state_headline(s))
        self.explain.setText(messages.state_explanation(s))
        # Colour is a supporting cue only: the icon shape and the text carry the meaning.
        # A light translucent tint works on both light and dark themes. (Qt reads 8-digit
        # hex as #AARRGGBB, so rgba() is used to avoid getting the CSS order wrong.)
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        self.card.setStyleSheet(
            f"#statusCard {{ border: 3px solid {color}; border-radius: 12px;"
            f" background-color: rgba({r}, {g}, {b}, 34); }}")
        locked = st.state is not LockState.UNLOCKED
        self.toggle.setText(self.tr("Unlock USB storage") if locked
                            else self.tr("Lock USB storage"))
        self.toggle.setAccessibleName(self.toggle.text())
        self.toggle.setEnabled(not busy)
        self.repair.setVisible(st.partial and not busy)
        self.check.setEnabled(not busy)
        self.busy_label.setVisible(busy)
        mode_name = {"storage": self.tr("Block USB storage (recommended)"),
                     "read_only": self.tr("Read-only"),
                     "all": self.tr("Advanced: block all USB except keyboards and mice")}[mode]
        self.mode_label.setText(self.tr("Lock mode: {0}. Change it in Settings.").format(mode_name))
        if st.warnings:
            items = "".join(f"<li>{messages.warning_text(w)}</li>" for w in st.warnings)
            note = self.tr("Please note")
            self.warnings.setText(f"<b>⚠ {note}</b><ul>{items}</ul>")
        else:
            self.warnings.setText("")
        lines = []
        for m in st.mechanisms:
            mark = self.tr("ON") if m.active else self.tr("off")
            lines.append(f"[{mark}] {messages.mechanism_text(m.name, m.description)}")
        if st.method:
            lines.append(self.tr("Method: {0}").format(st.method))
        self.mech_label.setText("\n".join(lines))


# --- Devices ------------------------------------------------------------------------


class DevicesPage(QWidget):
    trustRequested = Signal(object)  # UsbDevice
    untrustRequested = Signal(object)  # AllowedDevice

    def __init__(self, ctrl: Controller) -> None:
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(self.tr("<b>Connected USB devices</b>")))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([
            self.tr("Type"), self.tr("Name"), self.tr("ID (vendor:product)"),
            self.tr("Serial number"), self.tr("Status")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        for col in (0, 2, 3, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setIconSize(QSize(20, 20))
        self.table.itemSelectionChanged.connect(self._sel_changed)
        lay.addWidget(self.table, 3)

        row = QHBoxLayout()
        self.trust = QPushButton(self.tr("Trust this drive"))
        self.trust.setEnabled(False)
        self.trust.clicked.connect(self._trust)
        row.addWidget(self.trust)
        refresh = QPushButton(self.tr("Refresh"))
        refresh.clicked.connect(ctrl.refresh_devices)
        row.addWidget(refresh)
        row.addStretch()
        lay.addLayout(row)

        self.note = QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)

        lay.addWidget(QLabel(self.tr("<b>Trusted drives</b> (keep working while locked)")))
        self.trusted = QListWidget()
        lay.addWidget(self.trusted, 1)
        row2 = QHBoxLayout()
        self.untrust = QPushButton(self.tr("Remove from trusted"))
        self.untrust.clicked.connect(self._untrust)
        row2.addWidget(self.untrust)
        row2.addStretch()
        lay.addLayout(row2)

        ctrl.devicesChanged.connect(self.show_devices)
        ctrl.statusChanged.connect(lambda _st: self.show_trusted())
        self.show_trusted()

    def show_devices(self, devices: list[UsbDevice]) -> None:
        selected = self._selected()
        self.table.setRowCount(len(devices))
        allow = self.ctrl.saved().allowlist
        for r, d in enumerate(devices):
            type_item = QTableWidgetItem(icon(CATEGORY_ICON.get(d.category, "usb")),
                                         messages.category_text(d.category))
            type_item.setData(Qt.ItemDataRole.UserRole, d)
            if any(a.matches(d) for a in allow):
                status = self.tr("Trusted")
            elif d.blocked:
                status = self.tr("Blocked")
            else:
                status = self.tr("Allowed")
            cells = [type_item, QTableWidgetItem(d.name),
                     QTableWidgetItem(f"{d.vendor_id}:{d.product_id}"),
                     QTableWidgetItem(d.serial or "—"), QTableWidgetItem(status)]
            for c, item in enumerate(cells):
                self.table.setItem(r, c, item)
            if selected and d.spec == selected.spec:
                self.table.selectRow(r)
        self._sel_changed()

    def show_trusted(self) -> None:
        caps = self.ctrl.caps
        if not caps.allow_list:
            if "allowlist_linux_only" in caps.notes:
                self.note.setText(self.tr("Trusted drives are available on Linux only in this "
                                          "version of PortGuard."))
            else:
                self.note.setText(self.tr("Trusted drives need USBGuard. You can install it "
                                          "from the Settings tab."))
        else:
            self.note.setText(self.tr("Select a storage device and click \"Trust this drive\" "
                                      "to let it work while USB storage is locked."))
        self.trusted.clear()
        default_label = self.tr("Drive")
        for a in self.ctrl.saved().allowlist:
            item = QListWidgetItem(f"{a.label or default_label} — {a.spec}")
            item.setData(Qt.ItemDataRole.UserRole, a)
            self.trusted.addItem(item)
        self.untrust.setEnabled(caps.allow_list and self.trusted.count() > 0)

    def _selected(self) -> UsbDevice | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _sel_changed(self) -> None:
        d = self._selected()
        self.trust.setEnabled(bool(d and d.is_storage and self.ctrl.caps.allow_list))

    def _trust(self) -> None:
        d = self._selected()
        if d:
            self.trustRequested.emit(d)

    def _untrust(self) -> None:
        item = self.trusted.currentItem()
        if item:
            a: AllowedDevice = item.data(Qt.ItemDataRole.UserRole)
            self.untrustRequested.emit(a)


# --- Activity -----------------------------------------------------------------------


class ActivityPage(QWidget):
    def __init__(self, ctrl: Controller) -> None:
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([self.tr("Time"), self.tr("Event"),
                                              self.tr("User"), self.tr("Details")])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        refresh = QPushButton(self.tr("Refresh"))
        refresh.clicked.connect(self.reload)
        export = QPushButton(self.tr("Export to CSV…"))
        export.clicked.connect(self._export)
        row.addWidget(refresh)
        row.addWidget(export)
        row.addStretch()
        lay.addLayout(row)
        ctrl.logChanged.connect(self.reload)
        self.reload()

    def reload(self) -> None:
        entries = list(reversed(self.ctrl.activity()))  # newest first
        self.table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            ts = str(e.get("ts", ""))
            try:
                ts = datetime.fromisoformat(ts).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
            details = ", ".join(f"{k}: {v}" for k, v in e.items()
                                if k not in ("ts", "event", "user"))
            for c, text in enumerate([ts, messages.event_text(str(e.get("event", ""))),
                                      str(e.get("user", "")), details]):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, self.tr("Export activity log"),
                                              "portguard-activity.csv", "CSV (*.csv)")
        if path:
            export_csv(self.ctrl.activity(), Path(path))


# --- Settings -----------------------------------------------------------------------


class SettingsPage(QWidget):
    changePasswordRequested = Signal()
    resetPasswordRequested = Signal()
    restoreRequested = Signal()
    installUsbguardRequested = Signal()
    checkUpdatesRequested = Signal()
    autoUpdatesChanged = Signal(bool)
    languageChanged = Signal()
    autostartChanged = Signal(bool)

    def __init__(self, ctrl: Controller, autostart_enabled: bool) -> None:
        super().__init__()
        self.ctrl = ctrl
        p = ctrl.prefs
        lay = QVBoxLayout(self)

        mode_box = QGroupBox(self.tr("What should Lock do?"))
        ml = QVBoxLayout(mode_box)
        self.mode_group = QButtonGroup(self)
        self.r_storage = QRadioButton(self.tr("Block USB storage (recommended)"))
        self.r_ro = QRadioButton(self.tr("Read-only: drives can be read but not written"))
        self.r_all = QRadioButton(self.tr("Advanced: block ALL USB devices except keyboards, "
                                          "mice and hubs"))
        for i, r in enumerate((self.r_storage, self.r_ro, self.r_all)):
            self.mode_group.addButton(r, i)
            ml.addWidget(r)
        self.all_warning = QLabel(self.tr(
            "⚠ Advanced mode also blocks webcams, headsets, printers and phones plugged in "
            "after locking. Only use it if you understand the consequences."))
        self.all_warning.setWordWrap(True)
        self.all_warning.setStyleSheet("color: #d93025;")
        ml.addWidget(self.all_warning)
        self.mode_note = QLabel(self.tr("The new mode is used the next time you click Lock."))
        self.mode_note.setWordWrap(True)
        ml.addWidget(self.mode_note)
        {"storage": self.r_storage, "read_only": self.r_ro, "all": self.r_all}[p.mode] \
            .setChecked(True)
        self.mode_group.idClicked.connect(self._mode_clicked)
        lay.addWidget(mode_box)

        gen = QGroupBox(self.tr("General"))
        gl = QVBoxLayout(gen)
        self.autostart = QCheckBox(self.tr("Start PortGuard when I sign in"))
        self.autostart.setChecked(autostart_enabled)
        self.autostart.toggled.connect(self.autostartChanged)
        gl.addWidget(self.autostart)
        self.notify = QCheckBox(self.tr("Notify me when a blocked device is plugged in"))
        self.notify.setChecked(p.notify)
        self.notify.toggled.connect(lambda v: setattr(p, "notify", v))
        gl.addWidget(self.notify)
        lang_row = QHBoxLayout()
        lang_label = QLabel(self.tr("Language:"))
        lang_row.addWidget(lang_label)
        self.lang = QComboBox()
        # Without these, Windows accessibility tools announce the box as "General"
        # (the group title) instead of "Language".
        lang_label.setBuddy(self.lang)
        self.lang.setAccessibleName(lang_label.text().rstrip(":"))
        self.lang.addItem(self.tr("System default"), "system")
        self.lang.addItem("English", "en")
        self.lang.addItem("Kiswahili", "sw")
        self.lang.setCurrentIndex(max(0, self.lang.findData(p.language)))
        self.lang.currentIndexChanged.connect(self._lang_changed)
        lang_row.addWidget(self.lang)
        lang_row.addStretch()
        gl.addLayout(lang_row)
        lay.addWidget(gen)

        sec = QGroupBox(self.tr("Password and recovery"))
        sl = QHBoxLayout(sec)
        b1 = QPushButton(self.tr("Change password…"))
        b1.clicked.connect(self.changePasswordRequested)
        b2 = QPushButton(self.tr("Forgot password (administrator)…"))
        b2.clicked.connect(self.resetPasswordRequested)
        b3 = QPushButton(self.tr("Restore original settings…"))
        b3.clicked.connect(self.restoreRequested)
        for b in (b1, b2, b3):
            sl.addWidget(b)
        lay.addWidget(sec)

        self.ug_box = QGroupBox(self.tr("USBGuard (Linux)"))
        ul = QHBoxLayout(self.ug_box)
        ul.addWidget(QLabel(self.tr("USBGuard enables trusted drives and advanced mode.")), 1)
        self.ug_button = QPushButton(self.tr("Install USBGuard…"))
        self.ug_button.clicked.connect(self.installUsbguardRequested)
        ul.addWidget(self.ug_button)
        lay.addWidget(self.ug_box)

        upd = QGroupBox(self.tr("Updates"))
        ud = QVBoxLayout(upd)
        row = QHBoxLayout()
        self.upd_enabled = QCheckBox(self.tr("Allow checking GitHub for new versions"))
        self.upd_enabled.setChecked(p.update_check)
        self.upd_button = QPushButton(self.tr("Check now"))
        row.addWidget(self.upd_enabled, 1)
        row.addWidget(self.upd_button)
        ud.addLayout(row)
        self.upd_auto = QCheckBox(self.tr("Check automatically and notify me when a new "
                                          "version is out"))
        self.upd_auto.setChecked(p.update_auto)
        ud.addWidget(self.upd_auto)
        upd_note = QLabel(self.tr("PortGuard only contacts GitHub when this is allowed, at "
                                  "most once a day for automatic checks. No personal "
                                  "information is sent."))
        upd_note.setWordWrap(True)
        ud.addWidget(upd_note)

        def sync_updates() -> None:
            allowed = self.upd_enabled.isChecked()
            self.upd_button.setEnabled(allowed)
            self.upd_auto.setEnabled(allowed)

        def toggle_updates(v: bool) -> None:
            p.update_check = v
            sync_updates()
            self.autoUpdatesChanged.emit(v and p.update_auto)

        def toggle_auto(v: bool) -> None:
            p.update_auto = v
            self.autoUpdatesChanged.emit(v and p.update_check)

        self.upd_enabled.toggled.connect(toggle_updates)
        self.upd_auto.toggled.connect(toggle_auto)
        self.upd_button.clicked.connect(self.checkUpdatesRequested)
        sync_updates()
        lay.addWidget(upd)
        lay.addStretch()
        self._mode_clicked(self.mode_group.checkedId(), save=False)
        self.refresh_caps()

    def refresh_caps(self) -> None:
        caps = self.ctrl.caps
        self.r_ro.setEnabled(caps.read_only)
        self.r_all.setEnabled(caps.block_all)
        if not caps.block_all:
            self.r_all.setToolTip(self.tr("Available on Linux with USBGuard."))
        self.ug_box.setVisible("usbguard_missing" in caps.notes)

    def _mode_clicked(self, idx: int, save: bool = True) -> None:
        mode = ("storage", "read_only", "all")[max(0, idx)]
        if save:
            self.ctrl.prefs.mode = mode
        self.all_warning.setVisible(mode == "all")

    def _lang_changed(self) -> None:
        self.ctrl.prefs.language = str(self.lang.currentData())
        self.languageChanged.emit()
