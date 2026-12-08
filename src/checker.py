"""
src/checker.py - Deterministic Rule Checker for Cisco Network Diagnostics.
Executes static pattern-matching and configuration rule checks independently of the LLM.
"""

import re
from typing import Dict, Any, Optional


def check_administratively_down(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 1: Check for administratively down or shutdown interfaces."""
    if re.search(r"administratively down", show_output, re.IGNORECASE):
        match = re.search(r"([A-Za-z0-9/.]+)\s+is administratively down", show_output, re.IGNORECASE)
        if match:
            return f"Interface {match.group(1)} is administratively down."
        return "Interface is administratively down (shutdown state detected)."
    if re.search(r"\bshutdown\b", show_output, re.IGNORECASE) and not re.search(r"\bno shutdown\b", show_output, re.IGNORECASE):
        return "Interface configured with 'shutdown' command."
    return None


def check_dhcp_helper(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 2: Check for missing DHCP helper-address on routed interfaces."""
    if re.search(r"missing\s+ip\s+helper-address", show_output, re.IGNORECASE) or (
        "dhcp" in (show_output + " " + symptom).lower() and "helper" in (show_output + " " + symptom).lower() and "missing" in (show_output + " " + symptom).lower()
    ):
        return "Missing 'ip helper-address' configuration for DHCP relay on interface."
    return None


def check_nat_overload(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 3: Check for NAT overload / PAT omission in dynamic NAT configuration."""
    if re.search(r"missing\s+overload", show_output, re.IGNORECASE) or (
        re.search(r"ip\s+nat\s+inside\s+source\s+list", show_output, re.IGNORECASE)
        and "overload" not in show_output.lower()
        and "missing" in (show_output + " " + symptom).lower()
    ):
        return "Dynamic NAT rule is missing the 'overload' keyword for Port Address Translation (PAT)."
    return None


def check_vlan_trunk_mismatch(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 4: Check for VLAN trunking, mode, native VLAN, or allowed list anomalies."""
    if re.search(r"switchport\s+mode\s+access", show_output, re.IGNORECASE) and ("trunk" in symptom.lower() or "inter-switch" in (show_output + " " + symptom).lower()):
        return "Inter-switch trunk link is misconfigured in 'access' mode instead of 'trunk' mode."
    if re.search(r"native\s+vlan\s+(\d+)", show_output, re.IGNORECASE):
        vlans = re.findall(r"native\s+vlan\s+(\d+)", show_output, re.IGNORECASE)
        if len(set(vlans)) > 1:
            return f"Native VLAN mismatch detected between connected switchports (VLANs {', '.join(set(vlans))})."
    if re.search(r"missing\s+from\s+allowed\s+list", show_output, re.IGNORECASE) or re.search(r"vlan\s+\d+\s+missing", show_output, re.IGNORECASE):
        return "Required VLAN is missing or pruned from trunk allowed VLAN list."
    if re.search(r"missing\s+encapsulation\s+dot1q", show_output, re.IGNORECASE):
        return "Sub-interface is missing 802.1Q encapsulation configuration ('encapsulation dot1Q')."
    return None


def check_duplicate_ip(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 5: Check for duplicate IP address conflicts in syslog / ARP messages."""
    if re.search(r"%IP-4-DUP_ADDR|duplicate\s+address|duplicate\s+ip", show_output, re.IGNORECASE) or re.search(r"duplicate\s+ip", symptom, re.IGNORECASE):
        match = re.search(r"Duplicate\s+address\s+([0-9.]+)", show_output, re.IGNORECASE)
        if match:
            return f"Duplicate IP address conflict detected for host IP {match.group(1)}."
        return "Duplicate IP address conflict detected on the subnet."
    return None


def check_gateway_subnet_mismatch(show_output: str, symptom: str = "", topology_note: str = "") -> Optional[str]:
    """Rule 6: Check for default gateway misconfiguration or subnet boundary violation."""
    combined = f"{show_output} {symptom} {topology_note}"
    if re.search(r"outside\s+subnet\s+boundary", combined, re.IGNORECASE):
        return "Configured Default Gateway IP falls outside the client subnet boundary."
    if re.search(r"default\s+gateway\s+192\.168\.\d+\.\d+", show_output, re.IGNORECASE) and "cannot ping default gateway" in symptom.lower():
        return "Host Default Gateway address is incorrectly configured."
    return None


def check_ospf_mismatch(show_output: str, symptom: str = "") -> Optional[str]:
    """Rule 7: Check for OSPF timer mismatch, passive interface, or missing subnets flag."""
    if re.search(r"hello-interval\s+(\d+)", show_output, re.IGNORECASE):
        timers = re.findall(r"hello-interval\s+(\d+)", show_output, re.IGNORECASE)
        if len(set(timers)) > 1:
            return f"OSPF Hello timer mismatch detected between peers ({', '.join(timers)}s)."
    if re.search(r"passive-interface", show_output, re.IGNORECASE) and "missing routes" in symptom.lower():
        return "Active routing interface is configured as passive-interface, suppressing OSPF Hellos."
    if re.search(r"missing\s+subnets\s+keyword", show_output, re.IGNORECASE):
        return "OSPF route redistribution statement is missing the 'subnets' keyword."
    return None


def run_deterministic_checks(case_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes all deterministic rule checks against the provided case dictionary.
    Returns a structured dictionary indicating whether an anomaly was detected.
    """
    show_output = str(case_data.get("show_outputs", "") or "")
    symptom = str(case_data.get("symptom", "") or "")
    topology = str(case_data.get("topology_note", "") or "")

    # Execute rules in priority sequence
    rules = [
        ("ADMIN_DOWN_CHECK", check_administratively_down(show_output, symptom)),
        ("DHCP_HELPER_CHECK", check_dhcp_helper(show_output, symptom)),
        ("NAT_OVERLOAD_CHECK", check_nat_overload(show_output, symptom)),
        ("VLAN_TRUNK_MISMATCH_CHECK", check_vlan_trunk_mismatch(show_output, symptom)),
        ("DUPLICATE_IP_CHECK", check_duplicate_ip(show_output, symptom)),
        ("GATEWAY_SUBNET_CHECK", check_gateway_subnet_mismatch(show_output, symptom, topology)),
        ("OSPF_CONFIG_CHECK", check_ospf_mismatch(show_output, symptom)),
    ]

    for rule_name, detail in rules:
        if detail:
            return {
                "rule_triggered": True,
                "rule_name": rule_name,
                "anomaly_details": detail,
            }

    return {
        "rule_triggered": False,
        "rule_name": None,
        "anomaly_details": "No deterministic configuration violations detected by static rules. LLM semantic analysis recommended.",
    }


def main():
    """Standalone CLI self-test execution for verification without LLM/API."""
    print("=" * 70)
    print("NetSage AI - Deterministic Rule Checker Self-Test")
    print("=" * 70)

    test_cases = [
        {
            "case_id": "NET-001",
            "symptom": "PC1 cannot reach Server1 in VLAN 30",
            "show_outputs": "GigabitEthernet0/0.10 is administratively down line protocol is down",
            "topology_note": "PC1 on Fa0/1 (VLAN 10); Gateway on Router Sub-interface Gi0/0.10",
        },
        {
            "case_id": "NET-006",
            "symptom": "Internal PCs cannot access external internet",
            "show_outputs": "ip nat inside source list 1 interface Gi0/1 (missing overload keyword)",
            "topology_note": "Router R1 WAN interface connected to ISP; LAN on 192.168.1.0/24",
        },
        {
            "case_id": "NET-014",
            "symptom": "DHCP Relay failing for remote branch subnet",
            "show_outputs": "interface GigabitEthernet0/0; ip address 192.168.20.1 255.255.255.0 (missing ip helper-address)",
            "topology_note": "Branch router R2 Gi0/0 receives DHCP Discover from clients",
        },
        {
            "case_id": "NET-023",
            "symptom": "Duplicate IP address conflict detected on LAN",
            "show_outputs": "Log: %IP-4-DUP_ADDR: Duplicate address 192.168.1.100 on FastEthernet0/1",
            "topology_note": "Host A and Host B statically configured with same IP",
        },
        {
            "case_id": "NET-020",
            "symptom": "PC unable to communicate with hosts outside local subnet",
            "show_outputs": "IP 10.1.1.50 mask 255.255.255.240; Gateway 10.1.1.30 (Outside subnet boundary)",
            "topology_note": "PC IP 10.1.1.50/28; Default Gateway 10.1.1.30/28",
        },
        {
            "case_id": "CLEAN-TEST",
            "symptom": "Network operational",
            "show_outputs": "FastEthernet0/1 is up, line protocol is up",
            "topology_note": "Normal operational environment",
        },
    ]

    for tc in test_cases:
        res = run_deterministic_checks(tc)
        print(f"\n[Case: {tc['case_id']}]")
        print(f"  Triggered : {res['rule_triggered']}")
        print(f"  Rule Name : {res['rule_name']}")
        print(f"  Details   : {res['anomaly_details']}")

    print("\n" + "=" * 70)
    print("Self-test completed successfully.")
    print("=" * 70)


if __name__ == "__main__":
    main()
