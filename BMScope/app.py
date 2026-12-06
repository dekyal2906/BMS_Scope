import sys
import csv
import sqlite3
import random
from datetime import datetime
from collections import deque

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QComboBox,
    QFrame,
    QMessageBox,
    QFileDialog,
    QLineEdit,
    QSpinBox,
    QHeaderView,
    QTabWidget,
    QProgressBar,
)
from PySide6.QtGui import QPainter, QPen, QBrush, QColor

import pyqtgraph as pg


DB_NAME = "bmscope.db"


class BatteryGauge(QWidget):
    """Compact battery illustration whose fill follows the live SOC value."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.soc = 27.5
        self.setMinimumHeight(112)
        self.setMinimumWidth(230)

    def set_soc(self, value):
        self.soc = max(0.0, min(100.0, float(value)))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area = self.rect().adjusted(8, 10, -8, -10)
        body = area.adjusted(5, 10, -18, -10)
        tip = area.adjusted(area.width() - 13, area.height() * 0.36,
                            -2, -area.height() * 0.36)
        painter.setPen(QPen(QColor("#91A4B8"), 3))
        painter.setBrush(QBrush(QColor("#172635")))
        painter.drawRoundedRect(body, 12, 12)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#91A4B8")))
        painter.drawRoundedRect(tip, 3, 3)
        inner = body.adjusted(7, 7, -7, -7)
        fill_width = int(inner.width() * self.soc / 100.0)
        if self.soc >= 50:
            fill_color = QColor("#27C995")
        elif self.soc >= 20:
            fill_color = QColor("#E8B84B")
        else:
            fill_color = QColor("#F06B72")
        if fill_width > 0:
            painter.setBrush(QBrush(fill_color))
            painter.drawRoundedRect(inner.x(), inner.y(), fill_width,
                                    inner.height(), 7, 7)
        painter.setPen(QColor("#F3F7FB"))
        font = painter.font()
        font.setFamily("Segoe UI")
        font.setPointSize(19)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(body, Qt.AlignCenter, f"{self.soc:.1f}%")
        painter.end()


class BMScope(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(
            "BMScope — Battery Management & Diagnostic Platform"
        )

        self.resize(1500, 900)
        self.setMinimumSize(1180, 760)

        # =========================================================
        # BATTERY PARAMETERS
        # =========================================================

        self.rated_capacity = 210.0
        self.soh = 96.0
        self.soc = 27.5

        self.cell_voltages = [
            3.275,
            3.281,
            3.279,
            3.276,
            3.283,
            3.278,
            3.280,
            3.277,
        ]

        self.current = 0.0
        self.temperature = 31.4

        self.pack_voltage = sum(self.cell_voltages)

        self.remaining_capacity = (
            self.rated_capacity * self.soc / 100.0
        )

        # =========================================================
        # BMS STATUS
        # =========================================================

        self.chg_mos = True
        self.dsg_mos = True
        self.precharge = False
        self.balancing = False

        self.system_status = "NORMAL"
        self.mode = "Simulation"

        self.active_faults = []

        # =========================================================
        # GRAPH HISTORY
        # =========================================================

        self.voltage_history = deque(maxlen=120)
        self.current_history = deque(maxlen=120)
        self.soc_history = deque(maxlen=120)
        self.temperature_history = deque(maxlen=120)

        # =========================================================
        # DATABASE
        # =========================================================

        self.init_database()

        # =========================================================
        # BUILD UI
        # =========================================================

        self.build_ui()

        # =========================================================
        # UPDATE TIMER
        # =========================================================

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_system)
        self.timer.start(1000)

        self.log_event(
            "SYSTEM",
            "BMScope started in Simulation mode"
        )

    # =================================================================
    # DATABASE
    # =================================================================

    def init_database(self):

        conn = sqlite3.connect(DB_NAME)

        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS measurements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                voltage REAL,
                current REAL,
                soc REAL,
                soh REAL,
                temperature REAL,
                cell_delta REAL
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                event_type TEXT,
                message TEXT
            )
            """
        )

        conn.commit()
        conn.close()

    def log_event(self, event_type, message):

        conn = sqlite3.connect(DB_NAME)

        conn.execute(
            """
            INSERT INTO events
            (timestamp, event_type, message)
            VALUES (?, ?, ?)
            """,
            (
                datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                event_type,
                message,
            ),
        )

        conn.commit()
        conn.close()

    def log_measurement(self):

        cell_delta = (
            max(self.cell_voltages)
            - min(self.cell_voltages)
        )

        conn = sqlite3.connect(DB_NAME)

        conn.execute(
            """
            INSERT INTO measurements
            (
                timestamp,
                voltage,
                current,
                soc,
                soh,
                temperature,
                cell_delta
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                self.pack_voltage,
                self.current,
                self.soc,
                self.soh,
                self.temperature,
                cell_delta,
            ),
        )

        conn.commit()
        conn.close()

    # =================================================================
    # MAIN UI
    # =================================================================

    def build_ui(self):

        central = QWidget()

        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)

        main_layout.setContentsMargins(
            0,
            0,
            0,
            0
        )

        main_layout.setSpacing(0)

        # -------------------------------------------------------------
        # SIDEBAR
        # -------------------------------------------------------------

        self.sidebar = QFrame()

        self.sidebar.setObjectName("sidebar")

        self.sidebar.setFixedWidth(235)

        sidebar_layout = QVBoxLayout(
            self.sidebar
        )

        sidebar_layout.setContentsMargins(
            18,
            22,
            18,
            18
        )

        sidebar_layout.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)

        logo = QLabel("ϟ")
        logo.setFixedSize(42, 42)
        logo.setAlignment(Qt.AlignCenter)
        logo.setObjectName("brandLogo")
        logo.setFont(QFont("Segoe UI Symbol", 25, QFont.Bold))

        title = QLabel("BMScope")
        title.setObjectName("appTitle")
        title.setFont(QFont("Segoe UI", 23, QFont.Bold))

        brand_row.addWidget(logo)
        brand_row.addWidget(title)
        brand_row.addStretch()
        sidebar_layout.addLayout(brand_row)

        subtitle = QLabel(
            "Battery Management\n"
            "& Diagnostic Platform"
        )

        subtitle.setObjectName("subtitle")

        sidebar_layout.addWidget(subtitle)

        sidebar_layout.addSpacing(20)

        # -------------------------------------------------------------
        # PAGE STACK
        # -------------------------------------------------------------

        self.pages = QStackedWidget()

        page_names = [
            "Dashboard",
            "Cell Monitoring",
            "Thermal",
            "Safety & Protection",
            "Analytics",
            "Diagnostics",
            "Communication",
            "Manufacturing",
            "Settings",
        ]

        self.nav_buttons = []

        for index, name in enumerate(page_names):

            button = QPushButton(name)

            button.setCheckable(True)

            button.clicked.connect(
                lambda checked, i=index:
                self.change_page(i)
            )

            sidebar_layout.addWidget(button)

            self.nav_buttons.append(button)

        self.nav_buttons[0].setChecked(True)

        sidebar_layout.addStretch()

        self.mode_label = QLabel(
            "MODE\nSIMULATION"
        )

        self.mode_label.setObjectName(
            "modeLabel"
        )

        sidebar_layout.addWidget(
            self.mode_label
        )

        main_layout.addWidget(
            self.sidebar
        )

        main_layout.addWidget(
            self.pages
        )

        self.create_pages()

    # =================================================================
    # PAGE CONTAINER
    # =================================================================

    def page_container(self, title):

        page = QWidget()

        layout = QVBoxLayout(page)

        layout.setContentsMargins(
            28,
            24,
            28,
            24
        )

        layout.setSpacing(18)

        heading = QLabel(title)

        heading.setObjectName(
            "pageTitle"
        )

        heading.setFont(
            QFont(
                "Segoe UI",
                24,
                QFont.Bold
            )
        )

        layout.addWidget(
            heading
        )

        return page, layout

    # =================================================================
    # CARD
    # =================================================================

    def create_card(
        self,
        title,
        value,
        unit=""
    ):

        frame = QFrame()

        frame.setObjectName(
            "card"
        )

        layout = QVBoxLayout(frame)

        layout.setContentsMargins(
            18,
            15,
            18,
            15
        )

        title_label = QLabel(title)

        title_label.setObjectName(
            "cardTitle"
        )

        value_label = QLabel(value)

        value_label.setObjectName(
            "cardValue"
        )

        value_label.setFont(
            QFont(
                "Segoe UI",
                22,
                QFont.Bold
            )
        )

        unit_label = QLabel(unit)

        unit_label.setObjectName(
            "cardUnit"
        )

        layout.addWidget(
            title_label
        )

        layout.addWidget(
            value_label
        )

        layout.addWidget(
            unit_label
        )

        return frame, value_label

    # =================================================================
    # CHANGE PAGE
    # =================================================================

    def change_page(self, index):

        self.pages.setCurrentIndex(index)

        for button in self.nav_buttons:

            button.setChecked(False)

        if index < len(self.nav_buttons):

            self.nav_buttons[index].setChecked(
                True
            )

    # =================================================================
    # CREATE PAGES
    # =================================================================

    def create_pages(self):

        self.create_dashboard_page()

        self.create_cell_page()

        self.create_thermal_page()

        self.create_safety_page()

        self.create_analytics_page()

        self.create_diagnostics_page()

        self.create_communication_page()

        self.create_manufacturing_page()

        self.create_settings_page()

    # =================================================================
    # DASHBOARD PAGE
    # =================================================================

    def create_dashboard_page(self):

        page, layout = self.page_container("Dashboard")

        # TOP STATUS BAR
        top_frame = QFrame()
        top_frame.setObjectName("infoPanel")
        top_layout = QHBoxLayout(top_frame)
        top_layout.setContentsMargins(20, 15, 20, 15)

        left_status = QVBoxLayout()
        title = QLabel("Battery Management System")
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        subtitle = QLabel("Real-time battery monitoring and protection")
        subtitle.setObjectName("secondary")
        left_status.addWidget(title)
        left_status.addWidget(subtitle)
        top_layout.addLayout(left_status)
        top_layout.addStretch()

        self.status_label = QLabel("● NORMAL")
        self.status_label.setObjectName("statusNormal")
        self.status_label.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.dashboard_time = QLabel("--")
        self.dashboard_time.setObjectName("secondary")
        self.dashboard_time.setAlignment(Qt.AlignRight)

        status_right = QVBoxLayout()
        status_right.addWidget(self.status_label, alignment=Qt.AlignRight)
        status_right.addWidget(self.dashboard_time, alignment=Qt.AlignRight)
        top_layout.addLayout(status_right)
        layout.addWidget(top_frame)

        # MAIN DASHBOARD CARDS
        cards_frame = QFrame()
        cards_layout = QGridLayout(cards_frame)
        cards_layout.setSpacing(12)
        self.dashboard_values = {}

        dashboard_items = [
            ("Pack Voltage", "26.20", "V"),
            ("Current", "0.00", "A"),
            ("SOC", "27.5", "%"),
            ("SOH", "96.0", "%"),
            ("Temperature", "31.4", "°C"),
            ("Remaining Capacity", "57.75", "Ah"),
            ("Cell ΔV", "0.008", "V"),
            ("Power", "0.00", "W"),
        ]

        for index, (name, value, unit) in enumerate(dashboard_items):
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 16, 18, 16)

            name_label = QLabel(name)
            name_label.setObjectName("secondary")
            name_label.setFont(QFont("Segoe UI", 10))

            value_label = QLabel(value)
            value_label.setFont(QFont("Segoe UI", 24, QFont.Bold))

            unit_label = QLabel(unit)
            unit_label.setObjectName("secondary")

            card_layout.addWidget(name_label)
            card_layout.addWidget(value_label)
            card_layout.addWidget(unit_label)
            self.dashboard_values[name] = value_label

            cards_layout.addWidget(card, index // 4, index % 4)

        layout.addWidget(cards_frame)

        # LOWER INFORMATION AREA
        lower_frame = QFrame()
        lower_layout = QHBoxLayout(lower_frame)
        lower_layout.setSpacing(12)

        # BATTERY STATE
        battery_panel = QFrame()
        battery_panel.setObjectName("infoPanel")
        battery_layout = QVBoxLayout(battery_panel)
        battery_layout.setContentsMargins(20, 18, 20, 18)

        battery_title = QLabel("Battery Status")
        battery_title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        battery_layout.addWidget(battery_title)

        self.battery_gauge = BatteryGauge()
        battery_layout.addWidget(self.battery_gauge)

        soc_title = QLabel("State of Charge")
        soc_title.setObjectName("secondary")
        self.dashboard_soc_visual = QLabel("27.5%")
        self.dashboard_soc_visual.setAlignment(Qt.AlignCenter)
        self.dashboard_soc_visual.setFont(QFont("Segoe UI", 30, QFont.Bold))
        self.dashboard_soc_visual.setMinimumHeight(75)
        self.dashboard_soc_visual.setStyleSheet("""
            QLabel {
                border: 2px solid #3b82f6;
                border-radius: 14px;
                padding: 10px;
            }
        """)
        battery_layout.addWidget(soc_title)
        battery_layout.addWidget(self.dashboard_soc_visual)

        soh_row = QHBoxLayout()
        soh_name = QLabel("State of Health")
        soh_name.setObjectName("secondary")
        self.dashboard_soh_value = QLabel("96.0 %")
        self.dashboard_soh_value.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.dashboard_soh_value.setAlignment(Qt.AlignRight)
        soh_row.addWidget(soh_name)
        soh_row.addStretch()
        soh_row.addWidget(self.dashboard_soh_value)
        battery_layout.addLayout(soh_row)

        self.soh_progress = QProgressBar()
        self.soh_progress.setRange(0, 100)
        self.soh_progress.setValue(96)
        self.soh_progress.setTextVisible(False)
        self.soh_progress.setFixedHeight(9)
        self.soh_progress.setObjectName("healthProgress")
        battery_layout.addWidget(self.soh_progress)

        capacity_row = QHBoxLayout()
        capacity_name = QLabel("Remaining Capacity")
        capacity_name.setObjectName("secondary")
        self.dashboard_capacity_value = QLabel("57.75 Ah")
        self.dashboard_capacity_value.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.dashboard_capacity_value.setAlignment(Qt.AlignRight)
        capacity_row.addWidget(capacity_name)
        capacity_row.addStretch()
        capacity_row.addWidget(self.dashboard_capacity_value)
        battery_layout.addLayout(capacity_row)

        delta_row = QHBoxLayout()
        delta_name = QLabel("Cell Voltage Δ")
        delta_name.setObjectName("secondary")
        self.dashboard_delta_value = QLabel("0.008 V")
        self.dashboard_delta_value.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.dashboard_delta_value.setAlignment(Qt.AlignRight)
        delta_row.addWidget(delta_name)
        delta_row.addStretch()
        delta_row.addWidget(self.dashboard_delta_value)
        battery_layout.addLayout(delta_row)

        # POWER & SWITCHING
        power_panel = QFrame()
        power_panel.setObjectName("infoPanel")
        power_layout = QVBoxLayout(power_panel)
        power_layout.setContentsMargins(20, 18, 20, 18)

        power_title = QLabel("Power & Switching")
        power_title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        power_layout.addWidget(power_title)

        self.dashboard_mos = QLabel("CHG MOS: ON\nDSG MOS: ON\nBALANCING: OFF")
        self.dashboard_mos.setObjectName("infoPanel")
        self.dashboard_mos.setFont(QFont("Segoe UI", 12))
        self.dashboard_mos.setMinimumHeight(100)
        power_layout.addWidget(self.dashboard_mos)

        power_row = QHBoxLayout()
        power_name = QLabel("Power")
        power_name.setObjectName("secondary")
        self.dashboard_power_value = QLabel("0.00 W")
        self.dashboard_power_value.setFont(QFont("Segoe UI", 16, QFont.Bold))
        self.dashboard_power_value.setAlignment(Qt.AlignRight)
        power_row.addWidget(power_name)
        power_row.addStretch()
        power_row.addWidget(self.dashboard_power_value)
        power_layout.addLayout(power_row)

        current_row = QHBoxLayout()
        current_name = QLabel("Current")
        current_name.setObjectName("secondary")
        self.dashboard_current_value = QLabel("0.00 A")
        self.dashboard_current_value.setFont(QFont("Segoe UI", 16, QFont.Bold))
        self.dashboard_current_value.setAlignment(Qt.AlignRight)
        current_row.addWidget(current_name)
        current_row.addStretch()
        current_row.addWidget(self.dashboard_current_value)
        power_layout.addLayout(current_row)

        # PROTECTION
        protection_panel = QFrame()
        protection_panel.setObjectName("infoPanel")
        protection_layout = QVBoxLayout(protection_panel)
        protection_layout.setContentsMargins(20, 18, 20, 18)

        protection_title = QLabel("Protection Status")
        protection_title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        protection_layout.addWidget(protection_title)

        self.dashboard_protection = QLabel("SYSTEM STATUS: NORMAL\nACTIVE FAULTS: 0")
        self.dashboard_protection.setObjectName("infoPanel")
        self.dashboard_protection.setFont(QFont("Segoe UI", 12))
        self.dashboard_protection.setMinimumHeight(100)
        protection_layout.addWidget(self.dashboard_protection)

        protection_note = QLabel(
            "Protection logic monitors voltage,\n"
            "current, temperature and cell balance."
        )
        protection_note.setObjectName("secondary")
        protection_layout.addWidget(protection_note)

        lower_layout.addWidget(battery_panel, 1)
        lower_layout.addWidget(power_panel, 1)
        lower_layout.addWidget(protection_panel, 1)
        layout.addWidget(lower_frame)
        layout.addStretch()
        self.pages.addWidget(page)

    def create_cell_page(self):

        page, layout = self.page_container(
            "Cell Monitoring"
        )

        # -------------------------------------------------------------
        # SUMMARY CARDS
        # -------------------------------------------------------------

        summary_layout = QHBoxLayout()

        summary_layout.setSpacing(14)

        frame, self.cell_min = (
            self.create_card(
                "MIN CELL",
                "--",
                "V"
            )
        )

        summary_layout.addWidget(frame)

        frame, self.cell_max = (
            self.create_card(
                "MAX CELL",
                "--",
                "V"
            )
        )

        summary_layout.addWidget(frame)

        frame, self.cell_delta = (
            self.create_card(
                "CELL ΔV",
                "--",
                "V"
            )
        )

        summary_layout.addWidget(frame)

        frame, self.cell_balance = (
            self.create_card(
                "BALANCE",
                "--",
                ""
            )
        )

        summary_layout.addWidget(frame)

        layout.addLayout(
            summary_layout
        )

        # -------------------------------------------------------------
        # MAIN CELL AREA
        # -------------------------------------------------------------

        content_layout = QHBoxLayout()

        content_layout.setSpacing(18)

        # -------------------------------------------------------------
        # TABLE
        # -------------------------------------------------------------

        self.cell_table = QTableWidget(
            8,
            5
        )

        self.cell_table.setHorizontalHeaderLabels(
            [
                "Cell",
                "Voltage",
                "ΔV from Minimum",
                "Balance",
                "Status",
            ]
        )

        self.cell_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )

        self.cell_table.verticalHeader().setVisible(
            False
        )

        self.cell_table.setEditTriggers(
            QTableWidget.NoEditTriggers
        )

        self.cell_table.setSelectionMode(
            QTableWidget.NoSelection
        )

        content_layout.addWidget(
            self.cell_table,
            3
        )

        # -------------------------------------------------------------
        # CELL GRAPH
        # -------------------------------------------------------------

        self.cell_plot = pg.PlotWidget()

        self.cell_plot.setBackground(
            "#111820"
        )

        self.cell_plot.showGrid(
            x=True,
            y=True,
            alpha=0.18
        )

        self.cell_plot.setTitle(
            "Live Cell Voltage Profile",
            color="white",
            size="14pt"
        )

        self.cell_plot.setLabel(
            "left",
            "Voltage",
            units="V"
        )

        self.cell_plot.setLabel(
            "bottom",
            "Cell Number"
        )

        self.cell_plot.setXRange(
            1,
            8
        )

        self.cell_plot.setYRange(
            3.0,
            3.5
        )

        self.cell_curve = (
            self.cell_plot.plot(
                pen=pg.mkPen(
                    width=3
                ),
                symbol="o",
                symbolSize=9
            )
        )

        content_layout.addWidget(
            self.cell_plot,
            4
        )

        layout.addLayout(
            content_layout
        )

        self.pages.addWidget(
            page
        )

    # =================================================================
    # THERMAL PAGE
    # =================================================================

    def create_thermal_page(self):

        page, layout = self.page_container(
            "Thermal Management"
        )

        # -------------------------------------------------------------
        # THERMAL SUMMARY CARDS
        # -------------------------------------------------------------
        grid = QGridLayout()
        grid.setSpacing(14)

        self.thermal_values = {}

        thermal_items = [
            ("Ambient Temperature", "--", "°C"),
            ("MOS Temperature", "--", "°C"),
            ("Max Cell Temperature", "--", "°C"),
            ("Min Cell Temperature", "--", "°C"),
            ("Heating", "OFF", ""),
            ("Fan", "OFF", ""),
        ]

        for index, item in enumerate(thermal_items):
            frame, value_label = self.create_card(
                item[0], item[1], item[2]
            )
            self.thermal_values[item[0]] = value_label
            grid.addWidget(frame, index // 3, index % 3)

        layout.addLayout(grid)

        # -------------------------------------------------------------
        # LIVE THERMAL GRAPH
        # -------------------------------------------------------------
        thermal_panel = QFrame()
        thermal_panel.setObjectName("panel")
        thermal_layout = QVBoxLayout(thermal_panel)

        thermal_title = QLabel("Live Temperature Monitoring")
        thermal_title.setObjectName("sectionTitle")
        thermal_layout.addWidget(thermal_title)

        self.thermal_plot = pg.PlotWidget()
        self.thermal_plot.setBackground("#111820")
        self.thermal_plot.showGrid(x=True, y=True, alpha=0.18)
        self.thermal_plot.setTitle(
            "Battery Temperature Trend",
            color="white",
            size="14pt"
        )
        self.thermal_plot.setLabel("left", "Temperature", units="°C")
        self.thermal_plot.setLabel("bottom", "Sample")
        self.thermal_plot.setYRange(-10, 70)

        self.thermal_curve = self.thermal_plot.plot(
            pen=pg.mkPen(width=3)
        )

        thermal_layout.addWidget(self.thermal_plot)
        layout.addWidget(thermal_panel, 1)

        # -------------------------------------------------------------
        # STATUS INFORMATION
        # -------------------------------------------------------------
        self.thermal_status = QLabel(
            "Thermal status: NORMAL | Fan: OFF | Heating: OFF"
        )
        self.thermal_status.setObjectName("infoPanel")
        self.thermal_status.setWordWrap(True)
        layout.addWidget(self.thermal_status)

        note = QLabel(
            "Thermal values are simulated. Actual NTC placement, fan control, "
            "heating thresholds and protection limits depend on the BMS hardware."
        )
        note.setObjectName("infoPanel")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.pages.addWidget(page)

    # =================================================================
    # SAFETY PAGE
    # =================================================================

    def create_safety_page(self):

        page, layout = self.page_container(
            "Safety & Protection"
        )

        # Protection overview
        overview = QFrame()
        overview.setObjectName("infoPanel")
        ov = QHBoxLayout(overview)

        self.safety_state = QLabel("SYSTEM SAFE")
        self.safety_state.setObjectName("sectionTitle")

        self.active_fault_count = QLabel("Active faults: 0")
        self.active_fault_count.setObjectName("mutedText")

        self.safety_mos = QLabel("CHG MOS: ON   |   DSG MOS: ON")
        self.safety_mos.setObjectName("mutedText")

        ov.addWidget(self.safety_state)
        ov.addStretch()
        ov.addWidget(self.active_fault_count)
        ov.addSpacing(20)
        ov.addWidget(self.safety_mos)
        layout.addWidget(overview)

        grid = QGridLayout()
        grid.setSpacing(12)

        protection_names = [
            "Over Voltage",
            "Under Voltage",
            "Over Current",
            "Short Circuit",
            "Over Temperature",
            "Under Temperature",
            "Cell Imbalance",
        ]

        self.protection_labels = {}

        for index, name in enumerate(protection_names):
            frame = QFrame()
            frame.setObjectName("protectionCard")
            row = QHBoxLayout(frame)

            name_label = QLabel(name)
            state_label = QLabel("NORMAL")
            state_label.setObjectName("protectionNormal")

            row.addWidget(name_label)
            row.addStretch()
            row.addWidget(state_label)

            self.protection_labels[name] = state_label
            grid.addWidget(frame, index // 2, index % 2)

        layout.addLayout(grid)

        # Protection action/status panel
        action_panel = QFrame()
        action_panel.setObjectName("infoPanel")
        action_layout = QVBoxLayout(action_panel)

        title = QLabel("Protection Action")
        title.setObjectName("sectionTitle")
        action_layout.addWidget(title)

        self.mos_status = QLabel()
        self.mos_status.setObjectName("infoPanel")
        self.mos_status.setWordWrap(True)
        action_layout.addWidget(self.mos_status)

        self.protection_action = QLabel(
            "No protection action active. Battery operation is normal."
        )
        self.protection_action.setObjectName("mutedText")
        self.protection_action.setWordWrap(True)
        action_layout.addWidget(self.protection_action)

        layout.addWidget(action_panel)
        layout.addStretch()
        self.pages.addWidget(page)

    # =================================================================
    # ANALYTICS PAGE
    # =================================================================


    # =================================================================

    def create_analytics_page(self):

        page, layout = self.page_container(
            "Analytics"
        )

        # -------------------------------------------------------------
        # Summary cards
        # -------------------------------------------------------------
        summary = QGridLayout()
        summary.setSpacing(12)

        self.analytics_pack_value = QLabel("0.00 V")
        self.analytics_current_value = QLabel("0.00 A")
        self.analytics_soc_value = QLabel("0.0 %")
        self.analytics_temp_value = QLabel("0.0 °C")

        cards = [
            ("PACK VOLTAGE", self.analytics_pack_value),
            ("CURRENT", self.analytics_current_value),
            ("SOC", self.analytics_soc_value),
            ("TEMPERATURE", self.analytics_temp_value),
        ]

        for i, (title, value) in enumerate(cards):
            frame = QFrame()
            frame.setObjectName("card")
            card_layout = QVBoxLayout(frame)

            title_label = QLabel(title)
            title_label.setStyleSheet("color: #8fa3b8; font-size: 11px; font-weight: bold;")

            value.setStyleSheet("font-size: 22px; font-weight: bold; color: white;")

            card_layout.addWidget(title_label)
            card_layout.addWidget(value)
            summary.addWidget(frame, 0, i)

        layout.addLayout(summary)

        # -------------------------------------------------------------
        # Live analytics plots
        # -------------------------------------------------------------
        self.analytics_tabs = QTabWidget()

        self.analytics_plot = pg.PlotWidget()
        self.analytics_plot.setBackground("#111820")
        self.analytics_plot.showGrid(x=True, y=True, alpha=0.18)
        self.analytics_plot.setTitle("Pack Voltage Trend", color="white", size="14pt")
        self.analytics_plot.setLabel("left", "Voltage", units="V")
        self.analytics_plot.setLabel("bottom", "Sample")
        self.analytics_curve = self.analytics_plot.plot(pen=pg.mkPen(width=3))

        self.current_plot = pg.PlotWidget()
        self.current_plot.setBackground("#111820")
        self.current_plot.showGrid(x=True, y=True, alpha=0.18)
        self.current_plot.setTitle("Current Trend", color="white", size="14pt")
        self.current_plot.setLabel("left", "Current", units="A")
        self.current_plot.setLabel("bottom", "Sample")
        self.current_curve = self.current_plot.plot(pen=pg.mkPen(width=3))

        self.soc_plot = pg.PlotWidget()
        self.soc_plot.setBackground("#111820")
        self.soc_plot.showGrid(x=True, y=True, alpha=0.18)
        self.soc_plot.setTitle("State of Charge Trend", color="white", size="14pt")
        self.soc_plot.setLabel("left", "SOC", units="%")
        self.soc_plot.setLabel("bottom", "Sample")
        self.soc_curve = self.soc_plot.plot(pen=pg.mkPen(width=3))

        self.temperature_plot = pg.PlotWidget()
        self.temperature_plot.setBackground("#111820")
        self.temperature_plot.showGrid(x=True, y=True, alpha=0.18)
        self.temperature_plot.setTitle("Temperature Trend", color="white", size="14pt")
        self.temperature_plot.setLabel("left", "Temperature", units="°C")
        self.temperature_plot.setLabel("bottom", "Sample")
        self.temperature_curve = self.temperature_plot.plot(pen=pg.mkPen(width=3))

        self.analytics_tabs.addTab(self.analytics_plot, "Pack Voltage")
        self.analytics_tabs.addTab(self.current_plot, "Current")
        self.analytics_tabs.addTab(self.soc_plot, "SOC")
        self.analytics_tabs.addTab(self.temperature_plot, "Temperature")

        layout.addWidget(self.analytics_tabs)

        # -------------------------------------------------------------
        # Controls
        # -------------------------------------------------------------
        button_layout = QHBoxLayout()

        export_button = QPushButton("Export Measurements CSV")
        export_button.clicked.connect(self.export_csv)

        clear_button = QPushButton("Clear Graph History")
        clear_button.clicked.connect(self.clear_graph)

        button_layout.addWidget(export_button)
        button_layout.addWidget(clear_button)
        button_layout.addStretch()

        layout.addLayout(button_layout)

        self.pages.addWidget(page)

    # =================================================================
    # DIAGNOSTICS PAGE
    # =================================================================

    def create_diagnostics_page(self):

        page, layout = self.page_container(
            "Diagnostics"
        )

        heading = QLabel(
            "Fault Injection & Diagnostic Simulator"
        )

        heading.setFont(
            QFont(
                "Segoe UI",
                16,
                QFont.Bold
            )
        )

        layout.addWidget(
            heading
        )

        grid = QGridLayout()

        grid.setSpacing(12)

        faults = [
            "Over Voltage",
            "Under Voltage",
            "Over Current",
            "Short Circuit",
            "Over Temperature",
            "Under Temperature",
            "Cell Imbalance",
        ]

        for index, fault in enumerate(
            faults
        ):

            button = QPushButton(
                "Inject " + fault
            )

            button.clicked.connect(
                lambda checked,
                fault_name=fault:
                self.inject_fault(
                    fault_name
                )
            )

            grid.addWidget(
                button,
                index // 2,
                index % 2
            )

        clear_button = QPushButton(
            "CLEAR ALL FAULTS"
        )

        clear_button.setObjectName(
            "dangerButton"
        )

        clear_button.clicked.connect(
            self.clear_faults
        )

        grid.addWidget(
            clear_button,
            4,
            0,
            1,
            2
        )

        layout.addLayout(
            grid
        )

        self.diagnostic_status = QLabel(
            "No active faults."
        )

        self.diagnostic_status.setObjectName(
            "infoPanel"
        )

        self.diagnostic_status.setWordWrap(
            True
        )

        layout.addWidget(
            self.diagnostic_status
        )

        layout.addStretch()

        self.pages.addWidget(
            page
        )

    # =================================================================
    # COMMUNICATION PAGE
    # =================================================================

    def create_communication_page(self):

        page, layout = self.page_container(
            "Communication"
        )

        grid = QGridLayout()

        grid.setSpacing(12)

        self.communication_mode = (
            QComboBox()
        )

        self.communication_mode.addItems(
            [
                "Simulation",
                "Serial / USB",
                "CAN",
                "RS485",
            ]
        )

        self.communication_port = (
            QLineEdit()
        )

        self.communication_port.setText(
            "COM3"
        )

        self.communication_baud = (
            QComboBox()
        )

        self.communication_baud.addItems(
            [
                "9600",
                "19200",
                "38400",
                "57600",
                "115200",
                "250000",
                "500000",
            ]
        )

        self.communication_status = QLabel(
            "SIMULATION ACTIVE"
        )

        self.communication_status.setObjectName(
            "statusNormal"
        )

        grid.addWidget(
            QLabel("Data Mode"),
            0,
            0
        )

        grid.addWidget(
            self.communication_mode,
            0,
            1
        )

        grid.addWidget(
            QLabel("Port"),
            1,
            0
        )

        grid.addWidget(
            self.communication_port,
            1,
            1
        )

        grid.addWidget(
            QLabel("Baud Rate"),
            2,
            0
        )

        grid.addWidget(
            self.communication_baud,
            2,
            1
        )

        connect_button = QPushButton(
            "Connect"
        )

        connect_button.clicked.connect(
            self.connect_communication
        )

        grid.addWidget(
            connect_button,
            3,
            0
        )

        layout.addLayout(
            grid
        )

        layout.addWidget(
            self.communication_status
        )

        note = QLabel(
            "CAN and RS485 are currently UI-level "
            "configuration options. Actual hardware "
            "communication requires the BMS protocol, "
            "CAN message IDs or RS485 register map, "
            "baud rate and framing details."
        )

        note.setObjectName(
            "infoPanel"
        )

        note.setWordWrap(
            True
        )

        layout.addWidget(
            note
        )

        layout.addStretch()

        self.pages.addWidget(
            page
        )

    # =================================================================
    # MANUFACTURING PAGE
    # =================================================================

    def create_manufacturing_page(self):

        page, layout = self.page_container(
            "Manufacturing & Service"
        )

        grid = QGridLayout()

        grid.setSpacing(12)

        items = [
            (
                "Board Number",
                "BMS-001"
            ),
            (
                "Rated Capacity",
                "210 Ah"
            ),
            (
                "Number of Cells",
                "8"
            ),
            (
                "Number of NTC",
                "4"
            ),
            (
                "CAN",
                "Available"
            ),
            (
                "RS485",
                "Available"
            ),
            (
                "Active Balance",
                "Supported"
            ),
            (
                "Precharge",
                "Supported"
            ),
            (
                "Capacity Learning",
                "Profile Dependent"
            ),
            (
                "OCV-SOC Calibration",
                "Profile Dependent"
            ),
            (
                "IP Test",
                "Manufacturer Specific"
            ),
            (
                "Hi-Pot / Harness Test",
                "Manufacturer Specific"
            ),
        ]

        for index, item in enumerate(
            items
        ):

            frame = QFrame()

            frame.setObjectName(
                "card"
            )

            row = QHBoxLayout(
                frame
            )

            name_label = QLabel(
                item[0]
            )

            value_label = QLabel(
                item[1]
            )

            value_label.setObjectName(
                "secondary"
            )

            row.addWidget(
                name_label
            )

            row.addStretch()

            row.addWidget(
                value_label
            )

            grid.addWidget(
                frame,
                index // 2,
                index % 2
            )

        layout.addLayout(
            grid
        )

        layout.addStretch()

        self.pages.addWidget(
            page
        )

    # =================================================================
    # SETTINGS PAGE
    # =================================================================

    def create_settings_page(self):

        page, layout = self.page_container(
            "Settings"
        )

        grid = QGridLayout()

        grid.setSpacing(12)

        self.interval_spin = (
            QSpinBox()
        )

        self.interval_spin.setRange(
            100,
            5000
        )

        self.interval_spin.setValue(
            1000
        )

        self.interval_spin.setSuffix(
            " ms"
        )

        apply_button = QPushButton(
            "Apply Update Interval"
        )

        apply_button.clicked.connect(
            self.apply_interval
        )

        grid.addWidget(
            QLabel(
                "Simulation Update Interval"
            ),
            0,
            0
        )

        grid.addWidget(
            self.interval_spin,
            0,
            1
        )

        grid.addWidget(
            apply_button,
            0,
            2
        )

        self.operating_mode = (
            QComboBox()
        )

        self.operating_mode.addItems(
            [
                "Simulation",
                "Hardware - Serial / USB",
                "Hardware - CAN",
                "Hardware - RS485",
            ]
        )

        self.operating_mode.currentTextChanged.connect(
            self.change_mode
        )

        grid.addWidget(
            QLabel("Operating Mode"),
            1,
            0
        )

        grid.addWidget(
            self.operating_mode,
            1,
            1,
            1,
            2
        )

        layout.addLayout(
            grid
        )

        note = QLabel(
            "Simulation mode is currently active. "
            "Hardware communication should be implemented "
            "only after the actual BMS communication specification "
            "is available."
        )

        note.setObjectName(
            "infoPanel"
        )

        note.setWordWrap(
            True
        )

        layout.addWidget(
            note
        )

        layout.addStretch()

        self.pages.addWidget(
            page
        )

    # =================================================================
    # SIMULATION
    # =================================================================

    def simulate_bms(self):

        # -------------------------------------------------------------
        # Current
        # -------------------------------------------------------------

        if (
            "Over Current"
            not in self.active_faults
            and
            "Short Circuit"
            not in self.active_faults
        ):

            self.current += random.uniform(
                -0.15,
                0.15
            )

            self.current = max(
                -3.0,
                min(
                    3.0,
                    self.current
                )
            )

        # -------------------------------------------------------------
        # SOC
        # -------------------------------------------------------------

        if not self.active_faults:

            self.soc += random.uniform(
                -0.03,
                0.03
            )

            self.soc = max(
                0.0,
                min(
                    100.0,
                    self.soc
                )
            )

        # -------------------------------------------------------------
        # Cell voltage movement
        # -------------------------------------------------------------

        for index in range(
            len(self.cell_voltages)
        ):

            self.cell_voltages[
                index
            ] += random.uniform(
                -0.001,
                0.001
            )

        # Keep normal cell voltages realistic
        for index in range(
            len(self.cell_voltages)
        ):

            if (
                "Over Voltage"
                not in self.active_faults
                and
                "Under Voltage"
                not in self.active_faults
                and
                "Cell Imbalance"
                not in self.active_faults
            ):

                self.cell_voltages[
                    index
                ] = max(
                    3.20,
                    min(
                        3.38,
                        self.cell_voltages[
                            index
                        ]
                    )
                )

        # -------------------------------------------------------------
        # Temperature
        # -------------------------------------------------------------

        if (
            "Over Temperature"
            not in self.active_faults
            and
            "Under Temperature"
            not in self.active_faults
        ):

            self.temperature += random.uniform(
                -0.08,
                0.08
            )

            self.temperature = max(
                20.0,
                min(
                    45.0,
                    self.temperature
                )
            )

        # -------------------------------------------------------------
        # Fault injection
        # -------------------------------------------------------------

        if "Over Voltage" in self.active_faults:

            self.cell_voltages[0] = 3.55

        if "Under Voltage" in self.active_faults:

            self.cell_voltages[0] = 2.80

        if "Over Current" in self.active_faults:

            self.current = 55.0

        if "Short Circuit" in self.active_faults:

            self.current = 120.0

        if "Over Temperature" in self.active_faults:

            self.temperature = 65.0

        if "Under Temperature" in self.active_faults:

            self.temperature = -5.0

        if "Cell Imbalance" in self.active_faults:

            self.cell_voltages[0] = 3.36

            self.cell_voltages[7] = 3.18

        # -------------------------------------------------------------
        # Calculations
        # -------------------------------------------------------------

        self.pack_voltage = sum(
            self.cell_voltages
        )

        self.remaining_capacity = (
            self.rated_capacity
            * self.soc
            / 100.0
        )

        # -------------------------------------------------------------
        # Protection
        # -------------------------------------------------------------

        self.apply_protection_logic()

    # =================================================================
    # PROTECTION LOGIC
    # =================================================================

    def apply_protection_logic(self):

        self.system_status = "NORMAL"

        self.chg_mos = True
        self.dsg_mos = True

        self.balancing = False

        if "Over Voltage" in self.active_faults:

            self.chg_mos = False

        if "Under Voltage" in self.active_faults:

            self.dsg_mos = False

        if "Over Current" in self.active_faults:

            self.dsg_mos = False

        if "Short Circuit" in self.active_faults:

            self.chg_mos = False
            self.dsg_mos = False

        if "Over Temperature" in self.active_faults:

            self.chg_mos = False
            self.dsg_mos = False

        if "Under Temperature" in self.active_faults:

            self.chg_mos = False

        if "Cell Imbalance" in self.active_faults:

            self.balancing = True

        if self.active_faults:

            self.system_status = (
                "PROTECTION"
            )

    # =================================================================
    # MAIN UPDATE
    # =================================================================

    def update_system(self):

        self.simulate_bms()

        self.update_dashboard()

        self.update_cells()

        self.update_thermal()

        self.update_safety()

        self.update_diagnostics()

        self.update_analytics()

        self.log_measurement()

    # =================================================================
    # DASHBOARD UPDATE
    # =================================================================

    def update_dashboard(self):

        self.dashboard_values[
            "Pack Voltage"
        ].setText(
            f"{self.pack_voltage:.2f}"
        )

        self.dashboard_values[
            "Current"
        ].setText(
            f"{self.current:.2f}"
        )

        self.dashboard_values[
            "SOC"
        ].setText(
            f"{self.soc:.1f}"
        )

        self.dashboard_values[
            "SOH"
        ].setText(
            f"{self.soh:.1f}"
        )

        self.dashboard_values[
            "Temperature"
        ].setText(
            f"{self.temperature:.1f}"
        )

        self.dashboard_values[
            "Remaining Capacity"
        ].setText(
            f"{self.remaining_capacity:.2f}"
        )

        cell_delta = (
            max(self.cell_voltages)
            - min(self.cell_voltages)
        )

        self.dashboard_values[
            "Cell ΔV"
        ].setText(
            f"{cell_delta:.3f}"
        )

        power = (
            self.pack_voltage
            * self.current
        )

        self.dashboard_values[
            "Power"
        ].setText(
            f"{power:.2f}"
        )

        # -------------------------------------------------------------
        # Status
        # -------------------------------------------------------------

        if self.system_status == "NORMAL":

            self.status_label.setText(
                "● NORMAL"
            )

            self.status_label.setObjectName(
                "statusNormal"
            )

        else:

            self.status_label.setText(
                "● PROTECTION ACTIVE"
            )

            self.status_label.setObjectName(
                "statusDanger"
            )

        self.status_label.style().unpolish(
            self.status_label
        )

        self.status_label.style().polish(
            self.status_label
        )

        self.dashboard_time.setText(
            datetime.now().strftime(
                "%d %b %Y  %H:%M:%S"
            )
        )

        # Live battery visualisation
        self.battery_gauge.set_soc(self.soc)
        self.dashboard_soc_visual.setText(f"{self.soc:.1f}%")
        self.dashboard_soh_value.setText(f"{self.soh:.1f} %")
        self.soh_progress.setValue(int(max(0, min(100, self.soh))))
        self.dashboard_capacity_value.setText(
            f"{self.remaining_capacity:.2f} Ah"
        )
        self.dashboard_delta_value.setText(f"{cell_delta:.3f} V")

        self.dashboard_mos.setText(
            "CHG MOS: "
            + (
                "ON"
                if self.chg_mos
                else "OFF"
            )
            + "    |    DSG MOS: "
            + (
                "ON"
                if self.dsg_mos
                else "OFF"
            )
            + "    |    BALANCING: "
            + (
                "ACTIVE"
                if self.balancing
                else "OFF"
            )
        )

        self.dashboard_protection.setText(
            "SYSTEM STATUS: "
            + self.system_status
            + "    |    ACTIVE FAULTS: "
            + str(
                len(
                    self.active_faults
                )
            )
        )

    # =================================================================
    # CELL UPDATE
    # =================================================================

    def update_cells(self):

        minimum = min(
            self.cell_voltages
        )

        maximum = max(
            self.cell_voltages
        )

        delta = (
            maximum
            - minimum
        )

        self.cell_min.setText(
            f"{minimum:.3f}"
        )

        self.cell_max.setText(
            f"{maximum:.3f}"
        )

        self.cell_delta.setText(
            f"{delta:.3f}"
        )

        self.cell_balance.setText(
            "ACTIVE"
            if self.balancing
            else "OFF"
        )

        for row, voltage in enumerate(
            self.cell_voltages
        ):

            voltage_difference = (
                voltage - minimum
            )

            if voltage_difference > 0.050:

                status = "IMBALANCE"

            elif voltage_difference > 0.030:

                status = "WARNING"

            else:

                status = "NORMAL"

            if (
                self.balancing
                and voltage_difference > 0.010
            ):

                balance = "ON"

            else:

                balance = "OFF"

            values = [
                str(row + 1),
                f"{voltage:.3f} V",
                f"{voltage_difference:.3f} V",
                balance,
                status,
            ]

            for column, value in enumerate(
                values
            ):

                item = QTableWidgetItem(
                    value
                )

                self.cell_table.setItem(
                    row,
                    column,
                    item
                )

        self.cell_curve.setData(
            list(
                range(
                    1,
                    9
                )
            ),
            self.cell_voltages
        )

        self.cell_plot.setYRange(
            minimum - 0.03,
            maximum + 0.03
        )

    # =================================================================
    # THERMAL UPDATE
    # =================================================================

    def update_thermal(self):

        ambient = self.temperature - 2.0
        mos_temperature = self.temperature + abs(self.current) * 0.2
        max_temperature = self.temperature + 0.7
        min_temperature = self.temperature - 0.6

        heating = self.temperature < 5
        fan = self.temperature > 40

        self.thermal_values[
            "Ambient Temperature"
        ].setText(f"{ambient:.1f}")

        self.thermal_values[
            "MOS Temperature"
        ].setText(f"{mos_temperature:.1f}")

        self.thermal_values[
            "Max Cell Temperature"
        ].setText(f"{max_temperature:.1f}")

        self.thermal_values[
            "Min Cell Temperature"
        ].setText(f"{min_temperature:.1f}")

        self.thermal_values["Heating"].setText(
            "ON" if heating else "OFF"
        )

        self.thermal_values["Fan"].setText(
            "ON" if fan else "OFF"
        )

        # Update the live thermal graph using the existing simulation history.
        history = list(self.temperature_history)
        if history:
            x_values = list(range(1, len(history) + 1))
            self.thermal_curve.setData(x_values, history)

            low = min(history)
            high = max(history)
            margin = max(3.0, (high - low) * 0.20)
            self.thermal_plot.setYRange(
                low - margin,
                high + margin
            )

        if self.temperature >= 60:
            thermal_state = "CRITICAL"
        elif self.temperature >= 45:
            thermal_state = "WARNING"
        elif self.temperature <= 0:
            thermal_state = "LOW TEMPERATURE"
        else:
            thermal_state = "NORMAL"

        self.thermal_status.setText(
            f"Thermal status: {thermal_state} | "
            f"Fan: {'ON' if fan else 'OFF'} | "
            f"Heating: {'ON' if heating else 'OFF'}"
        )

    # =================================================================
    # SAFETY UPDATE
    # =================================================================

    def update_safety(self):

        active = []

        for name, label in self.protection_labels.items():
            if name in self.active_faults:
                label.setText("TRIGGERED")
                label.setObjectName("protectionDanger")
                active.append(name)
            else:
                label.setText("NORMAL")
                label.setObjectName("protectionNormal")

            label.style().unpolish(label)
            label.style().polish(label)

        count = len(active)
        self.active_fault_count.setText(
            f"Active faults: {count}"
        )

        if count == 0:
            self.safety_state.setText("SYSTEM SAFE")
            self.safety_state.setObjectName("sectionTitle")
            self.protection_action.setText(
                "No protection action active. Battery operation is normal."
            )
        else:
            self.safety_state.setText("PROTECTION ACTIVE")
            self.safety_state.setObjectName("protectionDanger")
            self.protection_action.setText(
                "Triggered protection: " + ", ".join(active)
                + ". The simulated BMS is applying its protection logic."
            )

        self.safety_state.style().unpolish(self.safety_state)
        self.safety_state.style().polish(self.safety_state)

        self.safety_mos.setText(
            "CHG MOS: " + ("ON" if self.chg_mos else "OFF")
            + "   |   DSG MOS: " + ("ON" if self.dsg_mos else "OFF")
        )

        self.mos_status.setText(
            "CHG MOS: " + ("ON" if self.chg_mos else "OFF")
            + "\nDSG MOS: " + ("ON" if self.dsg_mos else "OFF")
            + "\nPrecharge: " + ("ACTIVE" if self.precharge else "OFF")
        )

    # =================================================================
    # ANALYTICS UPDATE
    # =================================================================


    # =================================================================

    def update_analytics(self):

        self.voltage_history.append(self.pack_voltage)
        self.current_history.append(self.current)
        self.soc_history.append(self.soc)
        self.temperature_history.append(self.temperature)

        x_values = list(range(len(self.voltage_history)))

        self.analytics_curve.setData(x_values, list(self.voltage_history))
        self.current_curve.setData(x_values, list(self.current_history))
        self.soc_curve.setData(x_values, list(self.soc_history))
        self.temperature_curve.setData(x_values, list(self.temperature_history))

        self.analytics_pack_value.setText(f"{self.pack_voltage:.2f} V")
        self.analytics_current_value.setText(f"{self.current:.2f} A")
        self.analytics_soc_value.setText(f"{self.soc:.1f} %")
        self.analytics_temp_value.setText(f"{self.temperature:.1f} °C")

    def clear_graph(self):

        self.voltage_history.clear()
        self.current_history.clear()
        self.soc_history.clear()
        self.temperature_history.clear()

        self.analytics_curve.clear()
        self.current_curve.clear()
        self.soc_curve.clear()
        self.temperature_curve.clear()

        self.analytics_pack_value.setText("0.00 V")
        self.analytics_current_value.setText("0.00 A")
        self.analytics_soc_value.setText("0.0 %")
        self.analytics_temp_value.setText("0.0 °C")

    # =================================================================
    # DIAGNOSTICS UPDATE
    # =================================================================

    def update_diagnostics(self):

        if not self.active_faults:

            self.diagnostic_status.setText(
                "No active faults.\n"
                "System operating normally."
            )

        else:

            fault_text = "\n".join(
                "• " + fault
                for fault in self.active_faults
            )

            self.diagnostic_status.setText(
                "ACTIVE FAULTS:\n"
                + fault_text
            )

    # =================================================================
    # FAULT INJECTION
    # =================================================================

    def inject_fault(self, fault):

        if fault not in self.active_faults:

            self.active_faults.append(
                fault
            )

            self.log_event(
                "FAULT",
                "Simulation fault injected: "
                + fault
            )

    def clear_faults(self):

        if self.active_faults:

            self.log_event(
                "FAULT RESET",
                "All simulation faults cleared"
            )

        self.active_faults.clear()

        self.system_status = "NORMAL"

        self.current = 0.0

        self.temperature = 31.4

        self.cell_voltages = [
            3.275,
            3.281,
            3.279,
            3.276,
            3.283,
            3.278,
            3.280,
            3.277,
        ]

    # =================================================================
    # COMMUNICATION
    # =================================================================

    def connect_communication(self):

        selected = (
            self.communication_mode.currentText()
        )

        if selected == "Simulation":

            self.communication_status.setText(
                "SIMULATION ACTIVE"
            )

            self.communication_status.setObjectName(
                "statusNormal"
            )

            self.mode = "Simulation"

            self.mode_label.setText(
                "MODE\nSIMULATION"
            )

            return

        QMessageBox.information(
            self,
            "Communication",
            selected
            + " is currently a configuration "
              "interface only.\n\n"
              "Actual communication requires the "
              "BMS protocol specification."
        )

        self.communication_status.setText(
            selected.upper()
            + " — CONFIGURATION REQUIRED"
        )

    # =================================================================
    # MODE
    # =================================================================

    def change_mode(self, text):

        if text == "Simulation":

            self.mode = "Simulation"

            self.mode_label.setText(
                "MODE\nSIMULATION"
            )

            self.log_event(
                "MODE",
                "Changed to Simulation"
            )

        else:

            self.mode = text

            mode_name = (
                text.replace(
                    "Hardware - ",
                    ""
                )
                .upper()
            )

            self.mode_label.setText(
                "MODE\n"
                + mode_name
            )

            self.log_event(
                "MODE",
                "Selected "
                + text
            )

    # =================================================================
    # SETTINGS
    # =================================================================

    def apply_interval(self):

        interval = (
            self.interval_spin.value()
        )

        self.timer.setInterval(
            interval
        )

        self.log_event(
            "SETTINGS",
            "Simulation update interval set to "
            + str(interval)
            + " ms"
        )

    # =================================================================
    # CSV EXPORT
    # =================================================================

    def export_csv(self):

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Export Measurements",
            "bmscope_measurements.csv",
            "CSV Files (*.csv)"
        )

        if not filename:

            return

        conn = sqlite3.connect(
            DB_NAME
        )

        cursor = conn.execute(
            """
            SELECT
                timestamp,
                voltage,
                current,
                soc,
                soh,
                temperature,
                cell_delta
            FROM measurements
            ORDER BY id
            """
        )

        rows = cursor.fetchall()

        conn.close()

        with open(
            filename,
            "w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.writer(
                file
            )

            writer.writerow(
                [
                    "Timestamp",
                    "Pack Voltage",
                    "Current",
                    "SOC",
                    "SOH",
                    "Temperature",
                    "Cell Delta",
                ]
            )

            writer.writerows(
                rows
            )

        QMessageBox.information(
            self,
            "Export Complete",
            "Measurement data exported successfully."
        )

    # =================================================================
    # CLOSE
    # =================================================================

    def closeEvent(self, event):

        self.timer.stop()

        self.log_event(
            "SYSTEM",
            "BMScope closed"
        )

        event.accept()


# =====================================================================
# STYLE
# =====================================================================

STYLE = """

QMainWindow {
    background: #0b1117;
}

QWidget {
    color: #e6edf3;
    font-family: "Segoe UI";
    font-size: 13px;
}

#sidebar {
    background: #0f161e;
    border-right: 1px solid #263241;
}

#appTitle {
    color: white;
}

#subtitle {
    color: #7f8b99;
}

#pageTitle {
    color: white;
}

QPushButton {
    background: #151e28;
    border: 1px solid #263241;
    border-radius: 7px;
    padding: 10px 12px;
    color: #d9e1e8;
    text-align: left;
}

QPushButton:hover {
    background: #1b2733;
}

QPushButton:checked {
    background: #203344;
    border: 1px solid #4b8bb8;
    color: white;
}

#dangerButton {
    background: #5c2025;
    border: 1px solid #9d3c45;
    color: white;
    font-weight: bold;
}

#card {
    background: #111a23;
    border: 1px solid #253342;
    border-radius: 10px;
}

#cardTitle {
    color: #7f8b99;
    font-size: 12px;
}

#cardValue {
    color: white;
}

#cardUnit {
    color: #657384;
    font-size: 12px;
}

#secondary {
    color: #8b98a8;
}

#statusNormal {
    color: #54d18a;
}

#statusDanger {
    color: #ff5d68;
}

#infoPanel {
    background: #111a23;
    border: 1px solid #253342;
    border-radius: 8px;
    padding: 14px;
    color: #b9c4cf;
}

#modeLabel {
    background: #111a23;
    border: 1px solid #253342;
    border-radius: 8px;
    padding: 10px;
    color: #54d18a;
    font-weight: bold;
}

#protectionCard {
    background: #111a23;
    border: 1px solid #253342;
    border-radius: 8px;
}

#protectionNormal {
    color: #54d18a;
    font-weight: bold;
}

#protectionDanger {
    color: #ff5d68;
    font-weight: bold;
}

QTableWidget {
    background: #111a23;
    border: 1px solid #253342;
    gridline-color: #253342;
    selection-background-color: #203344;
}

QHeaderView::section {
    background: #17222d;
    color: #b9c4cf;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #253342;
}

QLineEdit,
QComboBox,
QSpinBox {
    background: #111a23;
    border: 1px solid #2a3949;
    border-radius: 6px;
    padding: 8px;
    color: #e6edf3;
}

QComboBox QAbstractItemView {
    background: #111a23;
    color: #e6edf3;
}

#brandLogo {
    color: #07131D;
    background: #48D6D0;
    border: 1px solid #75F0E5;
    border-radius: 12px;
    font-size: 27px;
    font-weight: bold;
}

#healthProgress {
    background: #263746;
    border: none;
    border-radius: 4px;
}

#healthProgress::chunk {
    background: #27C995;
    border-radius: 4px;
}

QProgressBar {
    background: #263746;
    border: 1px solid #34495B;
    border-radius: 5px;
    color: #E6EDF3;
    text-align: center;
}

QProgressBar::chunk {
    background: #27C995;
    border-radius: 4px;
}

QLabel {
    background: transparent;
}

"""


# =====================================================================
# MAIN
# =====================================================================

def main():

    app = QApplication(
        sys.argv
    )

    app.setStyleSheet(
        STYLE
    )

    window = BMScope()

    window.show()

    sys.exit(
        app.exec()
    )


if __name__ == "__main__":

    main()