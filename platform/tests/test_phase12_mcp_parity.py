"""Phase 12: parity between Python MCP and the embedded ESP-IDF MCP contract."""

import json
import unittest
from pathlib import Path

from vyron import mcp as mcp_module
from vyron import safety as safety_module
from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.mcp import McpService
from vyron.protocol import (
    CommandType,
    MODES,
    NOZZLE_MAX_ANGLE,
    NOZZLE_MIN_ANGLE,
    SPEED_DEFAULT,
    SPEED_MAX,
    SPEED_MIN,
)
from vyron.voice import VoiceConversationService

ROOT = Path(__file__).resolve().parents[2]
ESP_IDF = ROOT / "firmware" / "esp-idf"
CONTRACT = json.loads((ESP_IDF / "mcp_contract.json").read_text(encoding="utf-8"))
MCP_HEADER = (ESP_IDF / "components" / "vyron_core" / "include" / "vyron" / "mcp_bridge.hpp").read_text(
    encoding="utf-8"
)
MCP_SOURCE = (ESP_IDF / "components" / "vyron_core" / "src" / "mcp_bridge.cpp").read_text(
    encoding="utf-8"
)
SAFETY_SOURCE = (ESP_IDF / "components" / "vyron_core" / "src" / "safety.cpp").read_text(
    encoding="utf-8"
)


class McpContractParityTest(unittest.TestCase):
    def test_protocol_version_matches(self):
        self.assertEqual(CONTRACT["protocol_version"], "2024-11-05")
        self.assertEqual(CONTRACT["protocol_version"], mcp_module.PROTOCOL_VERSION)
        self.assertIn('kProtocolVersion = "2024-11-05"', MCP_HEADER)

    def test_command_types_match_python_protocol(self):
        python_types = {command.value for command in CommandType}
        self.assertEqual(set(CONTRACT["command_types"]), python_types)
        for name in python_types:
            self.assertIn('"%s"' % name, SAFETY_SOURCE, name)

    def test_shared_tools_exist_in_python_mcp_and_embedded_registry(self):
        device = SimulatedDevice()
        device.connect()
        hub = Hub(device)
        service = McpService(hub, voice_service=VoiceConversationService(hub=hub))
        python_tools = set(service.status()["tools"])
        shared = CONTRACT["shared_tools"]
        self.assertTrue(shared)
        for name in shared:
            self.assertIn(name, python_tools, name)
            self.assertIn('"%s"' % name, MCP_SOURCE, name)
        self.assertIn("vehicle.submit_command", shared)

    def test_argument_limits_match(self):
        limits = CONTRACT["limits"]
        self.assertEqual(limits["speed_min"], SPEED_MIN)
        self.assertEqual(limits["speed_max"], SPEED_MAX)
        self.assertEqual(limits["speed_default"], SPEED_DEFAULT)
        self.assertEqual(limits["nozzle_min_angle"], NOZZLE_MIN_ANGLE)
        self.assertEqual(limits["nozzle_max_angle"], NOZZLE_MAX_ANGLE)
        self.assertEqual(limits["modes"], list(MODES))
        self.assertEqual(limits["pump_fire_class"], safety_module.WATER_SAFE_FIRE_CLASS)
        self.assertEqual(limits["min_battery_v"], safety_module.MIN_BATTERY_V)
        self.assertEqual(limits["max_temperature_c"], safety_module.MAX_CONTROLLER_C)
        # The embedded header declares the same numeric limits.
        self.assertIn("kSpeedMin = %d" % SPEED_MIN, MCP_HEADER if "kSpeedMin" in MCP_HEADER else
                      (ESP_IDF / "components" / "vyron_core" / "include" / "vyron" / "safety.hpp").read_text(encoding="utf-8"))
        safety_header = (ESP_IDF / "components" / "vyron_core" / "include" / "vyron" / "safety.hpp").read_text(
            encoding="utf-8"
        )
        self.assertIn("kSpeedMax = %d" % SPEED_MAX, safety_header)
        self.assertIn("kSpeedDefault = %d" % SPEED_DEFAULT, safety_header)
        self.assertIn("kNozzleMinAngle = %d" % NOZZLE_MIN_ANGLE, safety_header)
        self.assertIn("kNozzleMaxAngle = %d" % NOZZLE_MAX_ANGLE, safety_header)

    def test_session_and_rate_limits_match(self):
        self.assertEqual(CONTRACT["session_ttl_seconds"], mcp_module.SESSION_TTL_SECONDS)
        self.assertEqual(CONTRACT["rate_limits"]["control_per_minute"],
                         mcp_module.CONTROL_CALLS_PER_WINDOW)
        self.assertEqual(CONTRACT["rate_limits"]["read_per_minute"],
                         mcp_module.READ_CALLS_PER_WINDOW)
        self.assertEqual(CONTRACT["rate_limits"]["voice_per_minute"],
                         mcp_module.VOICE_QUERY_CALLS_PER_WINDOW)
        self.assertEqual(CONTRACT["replay_cache_limit"], mcp_module.REPLAY_CACHE_LIMIT)
        self.assertIn("kSessionTtlMs = 30u * 60u * 1000u", MCP_HEADER)
        self.assertIn("kControlCallsPerWindow = 30", MCP_HEADER)
        self.assertIn("kReadCallsPerWindow = 120", MCP_HEADER)
        self.assertIn("kReplayCacheLimit = 8192", MCP_HEADER)

    def test_embedded_build_stays_isolated_from_arduino_sketch(self):
        sketch_dir = ROOT / "VYRON_X_Fire_Fighting_Car"
        for path in sketch_dir.rglob("*"):
            if path.is_file() and path.suffix in (".ino", ".h", ".cpp", ".cc"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn("firmware/esp-idf", text, str(path))
                self.assertNotIn("vyron_esp/", text, str(path))
        self.assertTrue((ESP_IDF / "CMakeLists.txt").is_file())
        self.assertTrue((ESP_IDF / "main" / "main.cc").is_file())


if __name__ == "__main__":
    unittest.main()
