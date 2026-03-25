import os
import time
import requests

BASE = os.environ.get("BASE_URL", "http://localhost:8000")

def main():
    r = requests.get(f"{BASE}/scenarios")
    r.raise_for_status()
    scenarios = r.json()["scenarios"]
    if not scenarios:
        print("No scenarios found in ./videos")
        return

    s = scenarios[0]
    r = requests.post(f"{BASE}/play", json={"scenario": s, "loop": False, "force": True})
    r.raise_for_status()
    print("Playing:", r.json())

    time.sleep(1)
    r = requests.get(f"{BASE}/status")
    r.raise_for_status()
    print("Status:", r.json())

    r = requests.post(f"{BASE}/stop")
    r.raise_for_status()
    print("Stop:", r.json())

if __name__ == "__main__":
    main()
