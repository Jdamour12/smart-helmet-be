"""
load_simulation_data.py — Load Simulated Data into Database
=============================================================
This script takes the data from our Phase 2 simulator, passes it
through the Phase 4 LoRa gateway, and loads it into the MySQL
database. This gives us real data to test the API and dashboard.

Run this AFTER starting the backend server (app.py).

Usage:
    python load_simulation_data.py

Authors: Jean D Amour KUBWIMANA, Jean de Dieu NIYONKURU
"""

import requests
import json
import sys
import os
import time

# API endpoint
API_URL = "http://localhost:8000"


def check_server():
    """Make sure the backend server is running."""
    try:
        r = requests.get(f"{API_URL}/api/health", timeout=5)
        data = r.json()
        print(f"[OK] Server is {data['status']}, database is {data['database']}")
        return True
    except requests.ConnectionError:
        print("[ERROR] Cannot connect to server at http://localhost:8000")
        print("        Make sure you run 'python app.py' first!")
        return False


def load_scenario_file(filepath: str) -> list:
    """Load a scenario JSON file."""
    with open(filepath, "r") as f:
        return json.load(f)


def send_packet(packet: dict) -> bool:
    """Send one packet to the backend API."""
    try:
        r = requests.post(f"{API_URL}/api/packets", json=packet, timeout=10)
        return r.status_code == 200
    except Exception as e:
        print(f"  [ERROR] {e}")
        return False


def main():
    print("=" * 60)
    print("  Load Simulation Data into Database")
    print("=" * 60)

    # Check server
    if not check_server():
        return

    # Find simulation data files
    sim_output = os.path.join(os.path.dirname(__file__), "..", "simulator", "output")

    if not os.path.exists(sim_output):
        print(f"\n[ERROR] Simulator output not found at: {sim_output}")
        print("        Run the simulator first:")
        print("        cd ../simulator && python sensor_simulator.py")
        return

    # Load each scenario
    scenarios = [
        "scenario_normal",
        "scenario_gas_leak",
        "scenario_fall",
        "scenario_helmet_off",
        "scenario_temp_spike",
    ]

    total_sent = 0
    total_success = 0

    for scenario_name in scenarios:
        filepath = os.path.join(sim_output, f"{scenario_name}.json")

        if not os.path.exists(filepath):
            print(f"\n  [SKIP] {scenario_name}.json not found")
            continue

        packets = load_scenario_file(filepath)
        print(f"\n  Loading {scenario_name} ({len(packets)} packets)...")

        success = 0
        for i, packet in enumerate(packets):
            if send_packet(packet):
                success += 1

            # Print progress every 20 packets
            if (i + 1) % 20 == 0:
                print(f"    Sent {i + 1}/{len(packets)}...")

        total_sent += len(packets)
        total_success += success
        print(f"    Done: {success}/{len(packets)} packets stored")

    # Show final stats
    print("\n" + "=" * 60)
    print(f"  Total packets sent:    {total_sent}")
    print(f"  Successfully stored:   {total_success}")
    print(f"  Failed:                {total_sent - total_success}")

    # Query stats from API
    try:
        r = requests.get(f"{API_URL}/api/stats")
        stats = r.json()["stats"]
        print(f"\n  Database now contains:")
        print(f"    Total readings:  {stats['total_readings']}")
        print(f"    Active helmets:  {stats['active_helmets']}")
        print(f"    Active alerts:   {stats['active_alerts']}")
        print(f"    Total alerts:    {stats['total_alerts_ever']}")
    except Exception:
        pass

    print("\n" + "=" * 60)
    print("  Data loaded! Open http://localhost:8000/docs to explore the API")
    print("=" * 60)


if __name__ == "__main__":
    main()
