# 5GorNot

5GorNot watches the active data SIM on an Android phone connected by **USB ADB**. It is intended for a laptop using that phone's hotspot: when Android reports LTE, the app blocks outbound traffic on the laptop's current default network interface. After Android reports 5G continuously for 10 seconds, it removes the gate. The interface keeps the cellular report separate from the observed firewall gate.

![Actual standby interface, captured on Linux](docs/screenshot.png)

The first screenshot shows the real app in standby; no phone or firewall simulation was used.

![Blocked-state layout with synthetic test telemetry](docs/screenshot-lte-simulated.png)

This second screenshot uses a **simulated LTE test state** to show the blocked layout. It is not a live carrier or firewall test.

## How it works

`detector.py` reads `settings get global multi_sim_data_call` and `dumpsys telephony.registry` through ADB. It resolves the active subscription to a phone ID from the latest matching registry event, then reads **only the current** `mTelephonyDisplayInfo` for that phone. The tested Airtel NSA forms are `network=LTE, overrideNetwork=NR_NSA` (displayed as 5G) and `network=LTE, overrideNetwork=NONE` (LTE). Missing or unrecognized data is `UNKNOWN`; an ADB failure is `DISCONNECTED`.

`state_machine.py` blocks immediately on a trusted LTE report and resets the 10-second recovery timer for any interruption, including unknown data or a data-SIM change. It checks the firewall before each decision and reports errors instead of claiming an operation succeeded. `firewall.py` installs or removes only the app's named rule. `main.py` runs detection and enforcement in a background thread; `ui.py` displays real events and session counters on the Tkinter main thread.

Unknown or disconnected readings **do not change an open gate**. A gate already blocked remains blocked until stable 5G is observed or the user restores it. This is visible in the UI and avoids guessing that missing data means LTE.

## Requirements and run

### Linux

- Python 3 with Tkinter (`python3-tk` on many distributions)
- Android platform tools (`adb`), `nftables`, `iproute2`, and `sudo`
- USB debugging enabled and authorized on the phone
- The phone hotspot as the laptop's default route
- Permission to run `sudo -n nft` for each firewall operation. Run `sudo -v` in a terminal before starting the app; credentials may expire during a long session. No sudoers changes are made.

```sh
sudo -v
python3 main.py
```

Keep a terminal available for emergency recovery. Start Protection begins monitoring. Stop + Restore stops monitoring and removes the gate. Emergency Restore does the same even when monitoring is already stopped. Closing the window requests restoration and stays open if that fails.

### Windows

Use Python 3 with Tkinter and `adb` on `PATH`, then launch a terminal **as Administrator**:

```powershell
python main.py
```

The Windows backend creates a named outbound Windows Defender Firewall rule on the current default route's interface and removes that rule on restore. **Windows enforcement has not been run or validated on Windows hardware yet.** Reproduce validation with an authorized USB ADB device and hotspot: confirm LTE installs the `5GorNot traffic gate` rule, outbound traffic on the hotspot stops, ADB continues working, stable 5G removes the rule, and Stop + Restore works while blocked. Check the rule with `Get-NetFirewallRule -DisplayName '5GorNot traffic gate'`.

## Emergency recovery

If the app or machine crashes while blocked, remove its gate in a privileged terminal:

```sh
sudo nft delete table inet savemd
```

On Windows, use an Administrator PowerShell terminal:

```powershell
Remove-NetFirewallRule -DisplayName '5GorNot traffic gate'
```

These commands target the app's dedicated table or rule. If `savemd` existed from the older prototype and lacks the current ownership marker, the app refuses to change it; inspect it with `sudo nft list table inet savemd` and use the Linux recovery command if it is the old gate.

## Testing

```sh
python3 -m unittest discover -s tests -v
```

The tests cover current versus historical display data, subscription mapping, immediate LTE blocking, uninterrupted 5G recovery, SIM changes, firewall failure reporting, the Linux rule's interface scope, and the Windows rule command path. Tests mock firewall operations and do not modify the host firewall. The screenshot was captured from the running Linux UI in standby. Live LTE/5G switching, a full firewall block and recovery, and Windows execution still need device testing.

## Limits

- Android's display state is an indicator, **not a guarantee of Airtel billing classification**. Polling and firewall application have finite latency; zero data leakage is not promised.
- The app protects the current default network interface, not individual downloads. A changed default route is reported as an error; restore and restart protection. Other routes, VPNs, and interface changes need separate live validation.
- USB ADB is the supported control channel. Wireless ADB on the gated interface may lose connectivity while blocked.
- Subscription-to-phone mapping comes from the latest matching registry event. Some Android builds may omit it or retain stale history; the app then may show `UNKNOWN` or require manual verification of the active SIM.
- No background service or automatic recovery after an OS crash is installed. Use the recovery command above.
