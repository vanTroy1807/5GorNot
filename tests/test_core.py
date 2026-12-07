import unittest
from unittest.mock import patch, Mock

from detector import get_network_state, resolve_phone_id
from state_machine import StateMachine, BLOCKED, ERROR, IDLE, PENDING_UNBLOCK
from firewall import FirewallError, do_block, do_unblock


class DetectorTests(unittest.TestCase):
    def test_current_display_info_only(self):
        dump = (
            "last known state:\n"
            "  Phone Id=0\n"
            "    mTelephonyDisplayInfo=TelephonyDisplayInfo {network=LTE, overrideNetwork=NONE}\n"
            "  Phone Id=1\n"
            "    mTelephonyDisplayInfo=TelephonyDisplayInfo {network=LTE, overrideNetwork=NR_NSA}\n"
            "local logs:\n"
            "  subId=6 phoneId=1\n"
            "  mTelephonyDisplayInfo=TelephonyDisplayInfo {network=LTE, overrideNetwork=NONE}\n"
        )
        self.assertEqual(resolve_phone_id("6", dump), "1")
        self.assertEqual(get_network_state("1", dump), "5G")
        self.assertEqual(get_network_state("9", dump), "UNKNOWN")
        dump = "Phone Id=0\n mTelephonyDisplayInfo=TelephonyDisplayInfo {network=LTE, overrideNetwork=NONE}\nlocal logs:\n mTelephonyDisplayInfo=TelephonyDisplayInfo {network=LTE, overrideNetwork=NR_NSA}\n"
        self.assertEqual(get_network_state("0", dump), "LTE")
        self.assertEqual(get_network_state(None, dump), "UNKNOWN")
        self.assertEqual(get_network_state("0", dump.replace("overrideNetwork=NONE", "overrideNetwork=SOMETHING")), "UNKNOWN")

    def test_latest_subscription_mapping(self):
        dump = "Phone Id=0\nPhone Id=1\nlocal logs:\nsubId=6 phoneId=0\nsubId=6 phoneId=1\n"
        self.assertEqual(resolve_phone_id("6", dump), "1")
        self.assertIsNone(resolve_phone_id("7", dump))
        self.assertIsNone(resolve_phone_id("6", dump + "PhoneId=1 subId=7\n"))


class StateMachineTests(unittest.TestCase):
    def test_immediate_block_and_stable_recovery(self):
        actual = {"blocked": False}
        clock = [0]
        events = []
        def block(): actual["blocked"] = True
        def unblock(): actual["blocked"] = False
        with patch("state_machine.is_blocked", side_effect=lambda: actual["blocked"]), \
             patch("state_machine.do_block", side_effect=block), \
             patch("state_machine.do_unblock", side_effect=unblock):
            machine = StateMachine(event=events.append, clock=lambda: clock[0])
            self.assertEqual(machine.observe("LTE", "6"), BLOCKED)
            self.assertEqual(machine.gate, "BLOCKED")
            self.assertEqual(machine.block_events, 1)
            self.assertEqual(machine.observe("5G", "6"), PENDING_UNBLOCK)
            clock[0] = 9
            self.assertEqual(machine.observe("5G", "6"), PENDING_UNBLOCK)
            machine.observe("UNKNOWN", "6")
            self.assertEqual(machine.gate, "BLOCKED")
            clock[0] = 20
            machine.observe("5G", "6")
            clock[0] = 29
            self.assertEqual(machine.observe("5G", "6"), PENDING_UNBLOCK)
            clock[0] = 30
            self.assertEqual(machine.observe("5G", "6"), IDLE)
            self.assertEqual(machine.gate, "OPEN")

    def test_failure_never_claims_blocked(self):
        with patch("state_machine.is_blocked", return_value=False), \
             patch("state_machine.do_block", side_effect=FirewallError("denied")):
            machine = StateMachine()
            self.assertEqual(machine.observe("LTE", "6"), ERROR)
            self.assertEqual(machine.gate, "OPEN")
            self.assertEqual(machine.error, "denied")

    def test_restore_failure_keeps_error_visible(self):
        with patch("state_machine.is_blocked", return_value=True), \
             patch("state_machine.do_unblock", side_effect=FirewallError("denied")):
            machine = StateMachine()
            self.assertFalse(machine.release())
            self.assertEqual(machine.state, ERROR)
            self.assertEqual(machine.gate, "BLOCKED")

    def test_sim_switch_restarts_recovery(self):
        clock = [0]
        with patch("state_machine.is_blocked", return_value=True), \
             patch("state_machine.do_unblock") as unblock:
            machine = StateMachine(clock=lambda: clock[0])
            machine.observe("5G", "6")
            clock[0] = 9
            machine.observe("5G", "7")
            clock[0] = 11
            machine.observe("5G", "7")
            unblock.assert_not_called()


class FirewallTests(unittest.TestCase):
    def test_linux_gate_scopes_uplink_and_preserves_loopback(self):
        with patch("firewall.sys.platform", "linux"), \
             patch("firewall.is_blocked", side_effect=[False, True]), \
             patch("firewall._linux_interface", return_value="wlan0"), \
             patch("firewall._nft", return_value=Mock(returncode=0)) as nft:
            self.assertTrue(do_block())
            script = nft.call_args.kwargs["input"]
            self.assertIn('oifname "wlan0" drop', script)
            self.assertNotIn('oifname "lo" drop', script)
            self.assertEqual(nft.call_args.args, ("-f", "-"))

    def test_windows_rule_uses_outbound_block_and_can_be_removed(self):
        with patch("firewall.sys.platform", "win32"), \
             patch("firewall.is_blocked", side_effect=[False, True, False]), \
             patch("firewall._windows_ps", return_value="") as powershell:
            self.assertTrue(do_block())
            self.assertIn("-Direction Outbound -Action Block", powershell.call_args.args[0])
            self.assertTrue(do_unblock())
            self.assertIn("Remove-NetFirewallRule", powershell.call_args.args[0])

    def test_unknown_table_is_not_removed(self):
        with patch("firewall.sys.platform", "linux"), \
             patch("firewall._nft", return_value=Mock(returncode=0, stdout="table inet savemd {}")) as nft:
            with self.assertRaises(FirewallError):
                do_unblock()
            self.assertEqual(nft.call_count, 1)


if __name__ == "__main__":
    unittest.main()
