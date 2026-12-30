"""Regression cases for actual and hypothetical charging states."""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location(
    "charger_calculations", pathlib.Path(__file__).parents[1] /
    "custom_components/sma_echarger22/calculations.py"
)
calc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calc)


def readings(code, currents=None, power=0, apparent=27):
    data = {calc.CHARGING_STATE: code, calc.CHARGE_POWER: power, calc.APPARENT_POWER: apparent}
    if currents is not None:
        data.update(zip(calc.CURRENT_CHANNELS, currents))
    return data


class ChargingTests(unittest.TestCase):
    def test_confirmed_disconnected(self):
        data = readings(200111, (-0.037, -0.040, -0.036))
        self.assertEqual(calc.charging_status(data), "disconnected")
        self.assertIs(calc.vehicle_connected(data), False)
        self.assertIs(calc.vehicle_charging(data), False)
        self.assertEqual(calc.active_phases(data), 0)
        self.assertEqual([calc.charging_current(data, i) for i in range(3)], [0, 0, 0])
        self.assertIsNone(calc.power_factor(data))

    def test_confirmed_connected_idle(self):
        data = readings(200112, (-0.038, -0.040, -0.037))
        self.assertEqual(calc.charging_status(data), "connected_idle")
        self.assertIs(calc.vehicle_connected(data), True)
        self.assertIs(calc.vehicle_charging(data), False)
        self.assertEqual(calc.active_phases(data), 0)
        self.assertEqual(calc.charging_current(data, 0), 0)
        self.assertIsNone(calc.power_factor(data))

    def test_confirmed_three_phase_charge(self):
        data = readings(200113, (-15.808, -15.761, -15.829), 10703.5, 10710.3)
        self.assertEqual(calc.charging_status(data), "charging")
        self.assertIs(calc.vehicle_connected(data), True)
        self.assertIs(calc.vehicle_charging(data), True)
        self.assertEqual(calc.active_phases(data), 3)
        self.assertEqual([calc.charging_current(data, i) for i in range(3)], [15.808, 15.761, 15.829])
        self.assertAlmostEqual(calc.power_factor(data), 0.999365, places=5)

    def test_one_and_two_phase(self):
        self.assertEqual(calc.active_phases(readings(200113, (-8, -.04, -.03))), 1)
        self.assertEqual(calc.active_phases(readings(200113, (-8, -8, -.03))), 2)
        self.assertEqual(calc.active_phases(readings(200113, (-.999, -1, 0))), 1)
        self.assertEqual(calc.active_phases(readings(200113, (8, 0, 8))), 2)

    def test_unknown_status_and_missing_values(self):
        unknown = readings(200114, (-16, -16, -16), 11000, 11000)
        self.assertEqual(calc.charging_status(unknown), "unknown_code")
        for fn in (calc.vehicle_connected, calc.vehicle_charging, calc.active_phases, calc.power_factor):
            self.assertIsNone(fn(unknown))
            self.assertIsNone(fn({}))
        self.assertIsNone(calc.charging_status({}))
        self.assertIsNone(calc.charging_current(unknown, 0))
        incomplete = readings(200113, (-16, -16))
        self.assertIsNone(calc.active_phases(incomplete))
        self.assertIsNone(calc.charging_current(incomplete, 2))

    def test_power_factor_limits(self):
        self.assertEqual(calc.power_factor(readings(200113, power=1001, apparent=1000)), 1.0)
         # A large physically inconsistent result or zero denominator is unknown.
        self.assertIsNone(calc.power_factor(readings(200113, power=1030, apparent=1000)))
        self.assertIsNone(calc.power_factor(readings(200113, power=100, apparent=0)))
        self.assertIsNone(calc.power_factor(readings(200113, power=-100, apparent=100)))
        self.assertIsNone(calc.power_factor(readings(200113, power=float("nan"), apparent=100)))

    def test_phase_charging_power(self):
        data = readings(200111)
        data.update(zip(calc.PHASE_POWER_CHANNELS, (-0.3, -0.1, -0.2)))
        self.assertEqual([calc.charging_phase_power(data, i) for i in range(3)], [0, 0, 0])
        data[calc.CHARGING_STATE] = 200112
        self.assertEqual(calc.charging_phase_power(data, 0), 0)
        data[calc.CHARGING_STATE] = 200113
        data.update(zip(calc.PHASE_POWER_CHANNELS, (3564.2, 3546.9, 3592.4)))
        self.assertAlmostEqual(sum(calc.charging_phase_power(data, i) for i in range(3)), 10703.5)
        data[calc.PHASE_POWER_CHANNELS[1]] = -0.1
        self.assertEqual(calc.charging_phase_power(data, 1), 0)
        self.assertEqual(data[calc.PHASE_POWER_CHANNELS[1]], -0.1)
        del data[calc.PHASE_POWER_CHANNELS[2]]
        self.assertIsNone(calc.charging_phase_power(data, 2))
        data[calc.CHARGING_STATE] = 200114
        self.assertIsNone(calc.charging_phase_power(data, 0))

    def test_huge_numbers_do_not_escape_validation(self):
        self.assertIsNone(calc.number({"test":10**400},"test"))

    def test_health_codes(self):
        channel = "health"
        for code, state in ((307,"ok"), (455,"warning"), (35,"error"), (303,"unknown_code")):
            self.assertEqual(calc.health_status({channel:code}, channel), state)
        self.assertIsNone(calc.health_status({}, channel))
        self.assertIsNone(calc.health_status({channel: "NaN"}, channel))


if __name__ == "__main__":
    unittest.main()
