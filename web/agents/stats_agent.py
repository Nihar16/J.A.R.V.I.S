#!/usr/bin/env python3
"""Jarvis stats agent (Linux).

Every few seconds writes stats.json with CPU, RAM, storage, network and GPU
usage for the System resources panel. Standard library only; GPU needs
nvidia-smi (NVIDIA) and is reported as null when no GPU is found.

  python3 stats_agent.py --out data/stats.json --disk / --every 3
"""
import argparse, json, os, shutil, subprocess, time


def cpu_times():
    with open("/proc/stat") as f:
        v = list(map(int, f.readline().split()[1:]))
    idle = v[3] + (v[4] if len(v) > 4 else 0)
    return idle, sum(v)


def mem():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, val = line.split(":", 1)
            info[k] = int(val.split()[0])  # kB
    total, avail = info["MemTotal"], info.get("MemAvailable", info["MemFree"])
    return {"pct": round((total - avail) / total * 100, 1),
            "used_gb": round((total - avail) / 1048576, 1), "total_gb": round(total / 1048576, 1)}


def disk(path):
    u = shutil.disk_usage(path)
    return {"pct": round(u.used / u.total * 100, 1),
            "used_gb": round(u.used / 1e9), "total_gb": round(u.total / 1e9)}


def net_bytes():
    rx = tx = 0
    with open("/proc/net/dev") as f:
        for line in f.readlines()[2:]:
            name, data = line.split(":", 1)
            name = name.strip()
            if name == "lo" or name.startswith(("veth", "docker", "br-", "virbr")):
                continue
            p = data.split()
            rx += int(p[0]); tx += int(p[8])
    return rx, tx


def gpu():
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        name, pct = out[0].rsplit(",", 1)
        return {"name": name.strip(), "pct": float(pct)}
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="stats.json")
    ap.add_argument("--disk", default="/", help="path whose filesystem is reported as storage")
    ap.add_argument("--every", type=float, default=3)
    a = ap.parse_args()
    i0, t0 = cpu_times(); r0, x0 = net_bytes(); last = time.time()
    while True:
        time.sleep(a.every)
        i1, t1 = cpu_times(); r1, x1 = net_bytes(); now = time.time(); dt = max(now - last, 0.1)
        cpu = 100 * (1 - (i1 - i0) / max(t1 - t0, 1))
        stats = {
            "time": int(now),
            "cpu": {"pct": round(cpu, 1), "cores": os.cpu_count()},
            "ram": mem(),
            "disk": disk(a.disk),
            "net": {"rx_mbps": round((r1 - r0) * 8 / dt / 1e6, 2), "tx_mbps": round((x1 - x0) * 8 / dt / 1e6, 2)},
            "gpu": gpu(),
        }
        tmp = a.out + ".tmp"
        with open(tmp, "w") as f:
            json.dump(stats, f)
        os.replace(tmp, a.out)
        i0, t0, r0, x0, last = i1, t1, r1, x1, now


if __name__ == "__main__":
    main()
