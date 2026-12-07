"""Own only the 5GorNot outbound gate on the active default interface."""

import json
import re
import subprocess
import sys

TABLE_NAME = "savemd"
RULE_NAME = "5GorNot traffic gate"


class FirewallError(RuntimeError):
    pass


def _run(args, input=None):
    try:
        result = subprocess.run(args, input=input, capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FirewallError(str(exc)) from exc
    return result


def _checked(args, input=None):
    result = _run(args, input)
    if result.returncode:
        raise FirewallError((result.stderr or result.stdout).strip() or "Firewall command failed")
    return result.stdout


def _linux_interface():
    try:
        route = json.loads(_checked(["ip", "-j", "route", "get", "1.1.1.1"]))
    except (ValueError, TypeError) as exc:
        raise FirewallError("Could not read default network interface") from exc
    if not route or not route[0].get("dev"):
        raise FirewallError("No default network interface")
    interface = route[0]["dev"]
    if not interface.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise FirewallError("Unexpected network interface name")
    return interface


def _nft(*args, input=None):
    return _run(["sudo", "-n", "nft", *args], input)


def _linux_rule(check_interface=True):
    result = _nft("list", "table", "inet", TABLE_NAME)
    if result.returncode:
        if "No such file" in result.stderr:
            return None
        raise FirewallError(result.stderr.strip() or "Cannot inspect nftables; run sudo -v")
    if 'comment "5GorNot gate"' not in result.stdout:
        raise FirewallError("Existing savemd table is not recognized; restore it manually")
    rule = re.search(r'oifname "([^"]+)" drop comment "5GorNot gate"', result.stdout)
    if not rule:
        raise FirewallError("5GorNot gate rule is missing; restore it manually")
    if check_interface and rule.group(1) != _linux_interface():
        raise FirewallError("Protected network interface changed; restore and restart protection")
    return result.stdout


def _windows_ps(script):
    return _checked(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])


def is_blocked():
    if sys.platform.startswith("linux"):
        return _linux_rule() is not None
    if sys.platform == "win32":
        script = (f"$r=@(Get-NetFirewallRule -DisplayName '{RULE_NAME}' -ErrorAction SilentlyContinue); "
                  "if($r.Count -eq 0){'NO'}else{ "
                  "if($r.Count -ne 1 -or $r[0].Enabled -ne 'True' -or $r[0].Direction -ne 'Outbound' -or $r[0].Action -ne 'Block'){throw 'Firewall gate rule changed'}; "
                  "$route=Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop | Sort-Object RouteMetric | Select-Object -First 1; "
                  "$f=Get-NetFirewallInterfaceFilter -AssociatedNetFirewallRule $r[0] -ErrorAction Stop; "
                  "if(!$route -or @($f.InterfaceAlias) -notcontains $route.InterfaceAlias){throw 'Protected network interface changed'}; 'YES' }")
        return _windows_ps(script).strip() == "YES"
    raise FirewallError("Unsupported operating system")


def do_block():
    if is_blocked():
        return True
    if sys.platform.startswith("linux"):
        interface = _linux_interface()
        # oifname scopes the gate to the active uplink and leaves ADB loopback reachable.
        script = (f"add table inet {TABLE_NAME}\n"
                  f"add chain inet {TABLE_NAME} gate {{ type filter hook output priority 0; policy accept; }}\n"
                  f'add rule inet {TABLE_NAME} gate oifname "{interface}" drop comment "5GorNot gate"\n')
        result = _nft("-f", "-", input=script)
        if result.returncode:
            raise FirewallError(result.stderr.strip() or "Could not install nftables gate")
    elif sys.platform == "win32":
        _windows_ps("$r=Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1; "
                    "if(!$r){throw 'No default route'}; "
                    f"New-NetFirewallRule -DisplayName '{RULE_NAME}' -Direction Outbound -Action Block -InterfaceAlias $r.InterfaceAlias -Profile Any -ErrorAction Stop | Out-Null")
    else:
        raise FirewallError("Unsupported operating system")
    if not is_blocked():
        raise FirewallError("Firewall gate was not observed after installation")
    return True


def do_unblock():
    if sys.platform.startswith("linux"):
        if _linux_rule(check_interface=False) is None:
            return True
        result = _nft("delete", "table", "inet", TABLE_NAME)
        if result.returncode:
            raise FirewallError(result.stderr.strip() or "Could not remove nftables gate")
    elif sys.platform == "win32":
        _windows_ps(f"$r=Get-NetFirewallRule -PolicyStore ActiveStore -ErrorAction Stop | Where-Object {{$_.DisplayName -eq '{RULE_NAME}'}}; "
                    f"if($r){{Remove-NetFirewallRule -DisplayName '{RULE_NAME}' -ErrorAction Stop}}")
    if is_blocked():
        raise FirewallError("Firewall gate remains installed")
    return True
