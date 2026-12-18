"""Fault-injection campaign: does the validator catch known mistakes, and only those?

1. Generate realistic, valid configs for each appliance. The value ranges are written out here by hand from
   the product descriptions, NOT read from the rule files, so this is an independent check of the rules
   rather than the rules checking themselves.
2. For every valid config, make one copy per fault type with exactly one known mistake in it.
3. Validate everything from files on disk (so loading and line lookup are included in the timing) and score:
     detected   the expected code is reported, on the expected field
     exact      nothing else is reported (no collateral noise)
     false alarm  a clean config gets an error

    python scripts/fault_injection.py --per-device 100
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from devcheck import Validator  # noqa: E402
from devcheck.paths import MISSING, get_path, set_path  # noqa: E402

# ------------------------------------------------------------------ valid configs, by hand

SUPPLY = {"DE": (230, 50), "FR": (230, 50), "UK": (240, 50), "US": (120, 60)}
FIRMWARE = {   # builds that are supported (not recalled, not below minimum) per model
    "WM-8A": ["2.4.0", "3.0.2", "3.2.0"], "WM-9B": ["3.0.0", "3.0.4", "3.3.1"], "WM-10C": ["3.2.0", "3.4.0"],
    "DW-14S": ["1.8.0", "2.1.0", "2.3.0"], "DW-13A": ["1.9.2", "2.2.0"],
    "OV-71P": ["4.0.0", "4.2.1", "4.4.1"], "OV-65C": ["3.5.0", "3.6.0", "3.8.2"],
    "FF-186": ["1.2.0", "2.1.0", "2.4.0"], "FF-203": ["2.0.0", "2.1.0", "2.3.0"],
}
RECALLED = {"WM-8A": "3.1.0", "DW-14S": "2.0.1", "OV-71P": "4.3.0", "FF-203": "2.2.0"}


def vtuple(v):
    return tuple(int(x) for x in v.split("."))


def _supply(rng, current_eu, current_us):
    market = rng.choice(list(SUPPLY))
    volts, hz = SUPPLY[market]
    amps = rng.choice(current_us if market == "US" else current_eu)
    return market, {"voltage_v": volts, "frequency_hz": hz, "max_current_a": amps}


def washing_machine(rng):
    model = rng.choice(["WM-8A", "WM-9B", "WM-10C"])
    fw = rng.choice(FIRMWARE[model])
    market, el = _supply(rng, [10, 16], [15])
    budget = el["voltage_v"] * el["max_current_a"] - 300
    programs = {"cotton": ((40, 90), (1000, 1600), (120, 200)), "synthetics": ((30, 60), (800, 1200), (90, 130)),
                "wool": ((20, 30), (400, 800), (40, 70)), "delicates": ((20, 40), (400, 800), (40, 60)),
                "eco_40_60": ((40, 60), (1000, 1400), (180, 220)), "quick_15": ((20, 30), (800, 1200), (15, 30))}
    name = rng.choice(list(programs))
    (t0, t1), (s0, s1), (d0, d1) = programs[name]
    drum = rng.choice([7, 8, 9, 10])
    cfg = {"device_type": "washing_machine", "model": model, "firmware": fw, "market": market, "electrical": el,
           "heater_power_w": min(rng.choice([1200, 1800, 2000]), budget), "drum_capacity_kg": drum,
           "program": {"name": name, "temperature_c": rng.randint(t0, t1) // 10 * 10,
                       "spin_rpm": rng.randint(s0, s1) // 100 * 100, "duration_min": rng.randint(d0, d1)},
           "features": {"child_lock": rng.random() < 0.5, "delay_start_h": rng.randint(0, 12)}}
    cfg["features"]["steam"] = drum >= 8 and vtuple(fw) >= (3, 0, 0) and rng.random() < 0.6
    return cfg


def dishwasher(rng):
    model = rng.choice(["DW-14S", "DW-13A"])
    fw = rng.choice(FIRMWARE[model])
    market, el = _supply(rng, [10, 16], [15])
    programs = {"eco_50": (45, 50), "auto": (45, 65), "intensive_70": (65, 70), "quick_45": (45, 50),
                "glass_40": (40, 45)}
    name = rng.choice(list(programs))
    hardness = round(rng.uniform(0, 30), 1)
    cfg = {"device_type": "dishwasher", "model": model, "firmware": fw, "market": market, "electrical": el,
           "heater_power_w": 1200 if market == "US" else 2000, "place_settings": rng.randint(12, 15),
           "program": {"name": name, "temperature_c": rng.randint(*programs[name])},
           "water": {"hardness_dh": hardness, "salt_enabled": hardness > 7 or rng.random() < 0.5,
                     "rinse_aid_level": rng.randint(0, 6)},
           "features": {"delay_start_h": rng.randint(0, 9),
                        "auto_door_open": vtuple(fw) >= (2, 1, 0) and rng.random() < 0.7}}
    if name != "quick_45":
        cfg["program"]["half_load"] = rng.random() < 0.3
    return cfg


def oven(rng):
    model = rng.choice(["OV-71P", "OV-65C"])
    fw = rng.choice(FIRMWARE[model])
    market = rng.choice(list(SUPPLY))
    volts, hz = SUPPLY[market]
    amps = {"US": 30, "UK": 13}.get(market, 16)
    heater = min(rng.choice([2800, 3000, 3400]), volts * amps - 150)
    max_t = rng.choice([250, 275, 300])
    can_steam = vtuple(fw) >= (4, 2, 0)
    mode = rng.choice(["conventional", "fan", "grill", "pyrolysis"] + (["steam_assist"] if can_steam else []))
    cfg = {"device_type": "oven", "model": model, "firmware": fw, "market": market,
           "electrical": {"voltage_v": volts, "frequency_hz": hz, "max_current_a": amps},
           "heater_power_w": heater, "cavity_volume_l": rng.choice([65, 71]), "max_temperature_c": max_t,
           "mode": {"name": mode, "target_temperature_c": rng.randint(150, 250)}, "door_lock": False,
           "features": {"meat_probe": rng.random() < 0.5}}
    steam = mode == "steam_assist" or (can_steam and mode != "pyrolysis" and rng.random() < 0.5)
    cfg["features"]["steam"] = steam
    if steam:
        cfg["features"]["water_tank_ml"] = rng.choice([800, 1000, 1300])
    if mode == "pyrolysis":
        cfg["mode"]["target_temperature_c"] = rng.choice([450, 465, 480])
        cfg["door_lock"] = True
    return cfg


def fridge_freezer(rng):
    model = rng.choice(["FF-186", "FF-203"])
    fw = rng.choice(FIRMWARE[model])
    market, el = _supply(rng, [3, 5], [5])   # 2 A at 240 V, or 3 A at 120 V, cannot carry a 350 W defrost heater
    energy = rng.choice("ABCDE")
    super_freeze = rng.random() < 0.3
    vacation = not super_freeze and rng.random() < 0.2
    ice = vtuple(fw) >= (2, 0, 0) and rng.random() < 0.4
    cfg = {"device_type": "fridge_freezer", "model": model, "firmware": fw, "market": market, "electrical": el,
           "heater_power_w": rng.choice([150, 200, 250] if energy in "AB" else [200, 300, 350]),
           "energy_class": energy,
           "compartments": {"fridge_c": rng.randint(3, 7), "freezer_c": rng.randint(-22, -18 if super_freeze else -17)},
           "features": {"super_freeze": super_freeze, "super_cool": not vacation and rng.random() < 0.2,
                        "vacation_mode": vacation, "ice_maker": ice},
           "door_alarm_s": rng.choice([60, 90, 120])}
    if ice or rng.random() < 0.3:
        cfg["features"]["water_connection"] = True
    return cfg


GENERATORS = {"washing_machine": washing_machine, "dishwasher": dishwasher, "oven": oven,
              "fridge_freezer": fridge_freezer}

# ------------------------------------------------------------------ faults, one at a time

REQUIRED = {"washing_machine": ["model", "firmware", "market", "electrical.voltage_v", "drum_capacity_kg",
                                "program.spin_rpm", "program.duration_min"],
            "dishwasher": ["model", "market", "place_settings", "program.temperature_c", "water.salt_enabled"],
            "oven": ["model", "firmware", "cavity_volume_l", "mode.target_temperature_c", "door_lock"],
            "fridge_freezer": ["model", "energy_class", "compartments.fridge_c", "compartments.freezer_c"]}
NUMERIC = {"washing_machine": ["drum_capacity_kg", "program.spin_rpm", "program.duration_min", "heater_power_w"],
           "dishwasher": ["place_settings", "water.hardness_dh", "water.rinse_aid_level", "heater_power_w"],
           "oven": ["cavity_volume_l", "max_temperature_c", "heater_power_w"],
           "fridge_freezer": ["compartments.fridge_c", "door_alarm_s", "heater_power_w"]}
# a value clearly outside what the product can do, per field (below, above)
OUTSIDE = {"drum_capacity_kg": (3, 15), "program.spin_rpm": (200, 2000), "program.duration_min": (5, 400),
           "place_settings": (4, 20), "water.rinse_aid_level": (-1, 9), "water.hardness_dh": (-5, 80),
           "cavity_volume_l": (30, 100), "max_temperature_c": (200, 350),
           "compartments.fridge_c": (0, 12), "compartments.freezer_c": (-30, -10), "door_alarm_s": (10, 600)}
ENUM_FIELD = {"washing_machine": "program.name", "dishwasher": "program.name", "oven": "mode.name",
              "fridge_freezer": "energy_class"}
GATED = {"washing_machine": ("WM-8A", "2.4.0", {"features.steam": True, "drum_capacity_kg": 8}, "features.steam"),
         "dishwasher": ("DW-14S", "1.8.0", {"features.auto_door_open": True}, "features.auto_door_open"),
         "oven": ("OV-71P", "4.0.0", {"features.steam": True, "features.water_tank_ml": 800, "mode.name": "fan",
                                      "door_lock": False, "mode.target_temperature_c": 200}, "features.steam"),
         "fridge_freezer": ("FF-186", "1.2.0", {"features.ice_maker": True, "features.water_connection": True},
                            "features.ice_maker")}


def _typo(word, rng):
    i = rng.randrange(len(word) - 1)
    return word[:i] + word[i + 1] + word[i] + word[i + 2:] if word[i] != word[i + 1] else word + "x"


def _incompatible(cfg, device, rng):
    if device == "washing_machine":
        c = set_path(set_path(cfg, "program.name", "wool"), "program.temperature_c", 30)
        c = set_path(set_path(c, "program.duration_min", 60), "program.spin_rpm", 1200)
        return c, "program.spin_rpm"
    if device == "dishwasher":
        return set_path(set_path(cfg, "water.hardness_dh", 20), "water.salt_enabled", False), "water.salt_enabled"
    if device == "oven":
        c = set_path(set_path(cfg, "mode.name", "pyrolysis"), "mode.target_temperature_c", 480)
        c = set_path(set_path(c, "features.steam", False), "features.water_tank_ml", MISSING)
        return set_path(c, "door_lock", False), "door_lock"
    c = set_path(set_path(cfg, "features.ice_maker", True), "features.water_connection", False)
    if tuple(int(x) for x in c["firmware"].split(".")) < (2, 0, 0):
        c = set_path(c, "firmware", "2.1.0")
    return c, "features.water_connection"


def inject(cfg, device, fault, rng):
    """(config or raw text, expected code, expected path) with exactly one mistake."""
    if fault == "missing_required":
        p = rng.choice(REQUIRED[device])
        return set_path(cfg, p, MISSING), "E101", p
    if fault == "wrong_type":
        p = rng.choice(NUMERIC[device])
        return set_path(cfg, p, str(get_path(cfg, p))), "E102", p
    if fault == "bad_format":
        if rng.random() < 0.5:
            return set_path(cfg, "model", cfg["model"].lower()), "E103", "model"
        return set_path(cfg, "firmware", "v" + cfg["firmware"]), "E103", "firmware"
    if fault in ("below_min", "above_max"):
        p = rng.choice([f for f in NUMERIC[device] if f in OUTSIDE] or list(OUTSIDE)[:1])
        lo, hi = OUTSIDE[p]
        return set_path(cfg, p, lo if fault == "below_min" else hi), ("E201" if fault == "below_min" else "E202"), p
    if fault == "bad_enum":
        p = ENUM_FIELD[device]
        return set_path(cfg, p, _typo(get_path(cfg, p), rng) if len(get_path(cfg, p)) > 1 else "Z"), "E203", p
    if fault == "incompatible":
        c, p = _incompatible(cfg, device, rng)
        return c, "E301", p
    if fault == "market_mismatch":
        return set_path(cfg, "market", "DE" if cfg["market"] == "US" else "US"), "E302", "electrical.voltage_v"
    if fault == "power_overload":
        lowest = {"oven": 10, "fridge_freezer": 2}.get(device, 6)
        c = set_path(cfg, "electrical.max_current_a", lowest)
        if device == "fridge_freezer":
            c = set_path(set_path(c, "heater_power_w", 380), "energy_class", "D")
        return c, "E303", "heater_power_w"
    if fault == "old_firmware_feature":
        model, fw, changes, path = GATED[device]
        c = set_path(set_path(cfg, "model", model), "firmware", fw)
        for k, v in changes.items():
            c = set_path(c, k, v)
        return c, "E304", path
    if fault == "recalled_firmware":
        model = next(m for m in RECALLED if m.startswith(cfg["model"][:2]))
        c = set_path(set_path(cfg, "model", model), "firmware", RECALLED[model])
        if device == "dishwasher":
            c = set_path(c, "features.auto_door_open", False)
        return c, "E305", "firmware"
    if fault == "unknown_field":
        optional = {"washing_machine": "features.child_lock", "dishwasher": "features.delay_start_h",
                    "oven": "features.meat_probe", "fridge_freezer": "door_alarm_s"}[device]
        parent, _, leaf = optional.rpartition(".")
        typo = (parent + "." if parent else "") + _typo(leaf, rng)
        value = get_path(cfg, optional)
        return set_path(set_path(cfg, optional, MISSING), typo, value), "W401", typo
    if fault == "broken_json":
        text = json.dumps(cfg, indent=2)
        commas = [i for i, ch in enumerate(text) if ch == ","]
        i = rng.choice(commas)
        return text[:i] + text[i + 1:], "E001", ""
    raise KeyError(fault)


FAULTS = ["missing_required", "wrong_type", "bad_format", "below_min", "above_max", "bad_enum", "incompatible",
          "market_mismatch", "power_overload", "old_firmware_feature", "recalled_firmware", "unknown_field",
          "broken_json"]

# ------------------------------------------------------------------ campaign


def run(per_device: int, seed: int, workdir: Path) -> list[dict]:
    rng = random.Random(seed)
    validator = Validator()
    rows = []
    for device, gen in GENERATORS.items():
        for k in range(per_device):
            base = gen(rng)
            cases = [("none", base, "", "")]
            for fault in FAULTS:
                cfg, code, path = inject(copy.deepcopy(base), device, fault, rng)
                cases.append((fault, cfg, code, path))
            for fault, cfg, code, path in cases:
                f = workdir / f"{device}_{k:03d}_{fault}.json"
                f.write_text(cfg if isinstance(cfg, str) else json.dumps(cfg, indent=2), encoding="utf-8")
                t0 = time.perf_counter()
                report = validator.validate_file(f)
                ms = (time.perf_counter() - t0) * 1000
                got = sorted({i.code for i in report.issues})
                hit = any(i.code == code and (not path or i.path == path) for i in report.issues) if code else None
                rows.append({"device": device, "case": k, "fault": fault, "expected": code, "path": path,
                             "reported": " ".join(got), "detected": hit,
                             "exact": (got == [code]) if code else (got == []),
                             "false_alarm": (not report.valid) if fault == "none" else None,
                             "ms": round(ms, 3)})
    return rows


def summarise(rows: list[dict]) -> dict:
    out = {"cases": len(rows), "per_fault": {}}
    for fault in FAULTS:
        r = [x for x in rows if x["fault"] == fault]
        out["per_fault"][fault] = {"n": len(r), "expected_code": r[0]["expected"],
                                   "detected": sum(x["detected"] for x in r) / len(r),
                                   "exact": sum(x["exact"] for x in r) / len(r)}
    clean = [x for x in rows if x["fault"] == "none"]
    faulty = [x for x in rows if x["fault"] != "none"]
    out["clean_configs"] = len(clean)
    out["false_alarm_rate"] = sum(x["false_alarm"] for x in clean) / len(clean)
    out["detection_rate"] = sum(x["detected"] for x in faulty) / len(faulty)
    out["exact_rate"] = sum(x["exact"] for x in faulty) / len(faulty)
    ms = [x["ms"] for x in rows]
    out["ms_median"] = statistics.median(ms)
    out["ms_p95"] = sorted(ms)[int(0.95 * len(ms))]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-device", type=int, default=100)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--keep", type=Path, help="also keep the generated config files in this folder")
    a = ap.parse_args(argv)
    if a.keep:
        a.keep.mkdir(parents=True, exist_ok=True)
        rows = run(a.per_device, a.seed, a.keep)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            rows = run(a.per_device, a.seed, Path(tmp))
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "fault_injection.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    s = summarise(rows)
    (a.out / "fault_injection_summary.json").write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    print(f"{s['cases']} configs ({s['clean_configs']} clean): detection {s['detection_rate']:.1%}, "
          f"exact {s['exact_rate']:.1%}, false alarms {s['false_alarm_rate']:.1%}, "
          f"median {s['ms_median']:.2f} ms per file")
    for fault, v in s["per_fault"].items():
        print(f"  {fault:<22} {v['expected_code']}  detected {v['detected']:6.1%}   exact {v['exact']:6.1%}")
    return s


if __name__ == "__main__":
    main()
