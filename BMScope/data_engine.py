import random
import time
from dataclasses import dataclass, field
from typing import List


@dataclass
class BMSData:
    timestamp: float = 0.0

    # Pack
    pack_voltage: float = 25.78
    current: float = 12.40
    power: float = 319.0

    # Battery state
    soc: float = 82.0
    soh: float = 96.0
    rated_capacity: float = 210.0
    remaining_capacity: float = 172.2
    cycle_count: int = 148

    # Temperature
    ambient_temperature: float = 30.0
    mos_temperature: float = 34.0
    ntc_temperatures: List[float] = field(
        default_factory=lambda: [31.0, 31.5, 32.0, 31.8]
    )

    # Cells
    cell_voltages: List[float] = field(
        default_factory=lambda: [
            3.222, 3.221, 3.224, 3.223,
            3.225, 3.221, 3.224, 3.223
        ]
    )

    # Switching / protection
    chg_mos: bool = True
    dsg_mos: bool = True
    precharge: bool = False
    balancing: bool = False
    fast_short_circuit: bool = True

    # Limits
    charge_current_limit: float = 100.0
    discharge_current_limit: float = 150.0
    limit_current: float = 0.0

    # Communication
    communication_status: str = "Simulation"

    # System
    system_status: str = "NORMAL"

    def calculate_values(self):
        self.pack_voltage = sum(self.cell_voltages)
        self.power = self.pack_voltage * self.current
        self.remaining_capacity = self.rated_capacity * self.soc / 100.0

        minimum = min(self.cell_voltages)
        maximum = max(self.cell_voltages)
        delta_v = maximum - minimum

        if delta_v > 0.050:
            self.system_status = "CELL IMBALANCE"
        elif any(t >= 60 for t in self.ntc_temperatures):
            self.system_status = "OVER TEMPERATURE"
        elif abs(self.current) > self.discharge_current_limit:
            self.system_status = "CURRENT LIMIT"
        else:
            self.system_status = "NORMAL"


class SimulationEngine:
    def __init__(self):
        self.data = BMSData()
        self.running = False
        self.last_update = time.time()

    def start(self):
        self.running = True
        self.last_update = time.time()

    def stop(self):
        self.running = False

    def update(self):
        """Generate one new simulated BMS sample."""
        if not self.running:
            return self.data

        now = time.time()

        self.data.current += random.uniform(-0.4, 0.4)
        self.data.current = max(0.0, min(self.data.current, 80.0))

        self.data.soc -= 0.002
        if self.data.soc < 20:
            self.data.soc = 82.0

        base_voltage = 3.220 + ((self.data.soc - 50) / 1000)
        for i in range(len(self.data.cell_voltages)):
            variation = random.uniform(-0.003, 0.003)
            self.data.cell_voltages[i] = base_voltage + variation

        target_temperature = 30.0 + abs(self.data.current) * 0.04
        self.data.ambient_temperature += (
            target_temperature - self.data.ambient_temperature
        ) * 0.05

        self.data.mos_temperature = self.data.ambient_temperature + 3.0

        for i in range(len(self.data.ntc_temperatures)):
            self.data.ntc_temperatures[i] = (
                self.data.ambient_temperature + random.uniform(0.0, 2.0)
            )

        minimum = min(self.data.cell_voltages)
        maximum = max(self.data.cell_voltages)
        self.data.balancing = (maximum - minimum > 0.015)

        self.data.timestamp = now
        self.data.calculate_values()
        self.last_update = now

        return self.data


class DataEngine:
    def __init__(self):
        self.simulation = SimulationEngine()
        self.mode = "Simulation"
        self.connected = False

    def set_mode(self, mode):
        """Supported modes: Simulation, Serial / USB, CAN, RS485."""
        self.mode = mode

    def connect(self):
        """
        Hardware communication remains disabled until the actual BMS
        protocol, registers, and message format are known.
        """
        if self.mode == "Simulation":
            self.simulation.start()
            self.connected = True
            return True

        self.connected = False
        return False

    def disconnect(self):
        self.simulation.stop()
        self.connected = False

    def read_data(self):
        if self.mode == "Simulation":
            return self.simulation.update()
        return None

    def get_status(self):
        if self.mode == "Simulation":
            return "SIMULATION ACTIVE"
        if not self.connected:
            return "NOT CONNECTED"
        return "CONNECTED"
