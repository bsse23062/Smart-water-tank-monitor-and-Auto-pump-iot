"""Reproduces the simulation results and figures used in the report (needs: python -m pip install matplotlib).
Usage (from project root):  python experiments/run_experiments.py"""
import json, os, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "simulator"))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, FancyArrowPatch
from fsm import PumpFSM, LOW, HIGH
from model import predict
from node import Tank

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "figures"); os.makedirs(OUT, exist_ok=True)
MODEL = json.load(open(os.path.join(os.path.dirname(__file__), "..", "simulator", "model.json")))
METRICS = json.load(open(os.path.join(os.path.dirname(__file__), "..", "simulator", "metrics.json")))
plt.rcParams.update({"font.family": "DejaVu Serif", "font.size": 7})


def run(n, seed, inject_dry_at=None, controller="fsm"):
    tank, fsm, hist, rows = Tank(seed), PumpFSM(), [], []
    naive_pump = 0
    for t in range(1, n + 1):
        pump = fsm.pump if controller == "fsm" else naive_pump
        lv = tank.step(pump, dryrun=(inject_dry_at is not None and t >= inject_dry_at))
        if controller == "fsm":
            fsm.update(lv); pump_now, state = fsm.pump, fsm.state
        else:
            naive_pump = 1 if lv < LOW else 0; pump_now, state = naive_pump, "NAIVE"
        slope = (lv - hist[0]) / len(hist) if hist else 0.0
        hist.append(lv); hist = hist[-3:]
        rows.append((t, lv, pump_now, state, predict(MODEL, lv, slope, pump_now)))
    return rows


res = {}
# ---- scenario A: normal operation ----
A = run(1500, seed=3)
sw = lambda rows: sum(1 for i in range(1, len(rows)) if rows[i][2] != rows[i - 1][2])
fills = [i for i in range(1, len(A)) if A[i][3] == "FILLING" and A[i - 1][3] == "IDLE"]
leads = []
for i in fills:
    j = i
    while j > 0 and A[j - 1][4] >= 0.5 and A[j - 1][3] == "IDLE": j -= 1
    leads.append(i - j)
res["A_ticks"] = len(A); res["A_pump_starts"] = len(fills); res["A_switches_fsm"] = sw(A)
res["A_min_level"] = round(min(r[1] for r in A), 2); res["A_max_level"] = round(max(r[1] for r in A), 2)
res["A_fault_ticks"] = sum(1 for r in A if r[3] == "FAULT")
res["A_warning_lead_mean_ticks"] = round(sum(leads) / len(leads), 1) if leads else None
res["A_warning_lead_min_ticks"] = min(leads) if leads else None
# ---- naive single-threshold controller (no hysteresis) ----
N = run(1500, seed=3, controller="naive")
res["A_switches_naive"] = sw(N)
# ---- scenario B: dry-run fault ----
B = run(400, seed=3, inject_dry_at=60)
first_fault = next((r[0] for r in B if r[3] == "FAULT"), None)
fill_before = next((r[0] for r in B if r[3] == "FILLING"), None)
res["B_first_filling_tick"] = fill_before; res["B_first_fault_tick"] = first_fault
res["B_pump_on_ticks_before_fault"] = (first_fault - fill_before) if first_fault and fill_before else None
res["B_pump_on_after_fault_first_20"] = sum(r[2] for r in B if first_fault and first_fault <= r[0] < first_fault + 10)
res["model"] = METRICS
json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1)
print(json.dumps(res, indent=1))


def save(name): plt.savefig(os.path.join(OUT, name), dpi=250, bbox_inches="tight"); plt.close()


# ---- Fig: normal operation ----
fig, (a1, a2) = plt.subplots(2, 1, figsize=(3.4, 2.7), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
seg = A[:700]
a1.plot([r[0] for r in seg], [r[1] for r in seg], lw=0.9, color="#1f5fa8", label="level")
a1.axhline(LOW, color="red", ls="--", lw=0.7); a1.axhline(HIGH, color="green", ls="--", lw=0.7)
a1.text(5, LOW + 2, "ON < 20 %", color="red", fontsize=6); a1.text(5, HIGH + 2, "OFF >= 90 %", color="green", fontsize=6)
a1.set_ylabel("Level (%)"); a1.set_ylim(0, 105); a1.legend(loc="lower right", fontsize=6, frameon=False)
a2.step([r[0] for r in seg], [r[2] for r in seg], where="post", color="#b5651d", lw=0.9)
a2.set_ylabel("Pump"); a2.set_yticks([0, 1]); a2.set_xlabel("Time (readings, 1 per second)")
save("fig_sim.png")
# ---- Fig: hysteresis vs naive ----
fig, (a1, a2) = plt.subplots(2, 1, figsize=(3.4, 2.6), sharex=True, gridspec_kw={"hspace": 0.55})
lo, hi = max(1, fills[0] - 40), fills[0] + 120
for ax, rows, ttl in ((a1, N, "Single threshold (no hysteresis)"), (a2, A, "Hysteresis FSM (20 % / 90 %)")):
    seg = [r for r in rows if lo <= r[0] <= hi]
    ax.step([r[0] for r in seg], [r[2] for r in seg], where="post", lw=0.9, color="#b5651d"); ax.set_ylim(-0.1, 1.2)
    ax.set_title(ttl, fontsize=7); ax.set_ylabel("Pump"); ax.set_yticks([0, 1])
a2.set_xlabel("Time (readings)")
save("fig_hyst.png")
# ---- Fig: dry-run fault ----
fig, (a1, a2) = plt.subplots(2, 1, figsize=(3.4, 2.4), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
seg = B[:260]
a1.plot([r[0] for r in seg], [r[1] for r in seg], lw=0.9, color="#1f5fa8"); a1.set_ylabel("Level (%)")
a1.axvline(60, color="gray", ls=":", lw=0.8); a1.text(62, 70, "pump made\nineffective", fontsize=6)
if first_fault: a1.axvline(first_fault, color="red", ls="--", lw=0.8); a1.text(first_fault + 3, 60, "FAULT", color="red", fontsize=6)
a2.step([r[0] for r in seg], [r[2] for r in seg], where="post", color="#b5651d", lw=0.9); a2.set_yticks([0, 1]); a2.set_ylabel("Pump")
a2.set_xlabel("Time (readings)")
save("fig_fault.png")
# ---- Fig: confusion matrix ----
fig, ax = plt.subplots(figsize=(2.3, 2.0))
cm = [[METRICS["tn"], METRICS["fp"]], [METRICS["fn"], METRICS["tp"]]]
ax.imshow(cm, cmap="Blues")
for i in range(2):
    for j in range(2): ax.text(j, i, cm[i][j], ha="center", va="center", fontsize=9, color="white" if cm[i][j] > 400 else "black")
ax.set_xticks([0, 1]); ax.set_yticks([0, 1]); ax.set_xticklabels(["pred OK", "pred empty"]); ax.set_yticklabels(["true OK", "true empty"])
save("fig_cm.png")
# ---- Fig: model response ----
fig, ax = plt.subplots(figsize=(3.4, 2.1))
xs = list(range(0, 101))
for slope, pump, c, lab in ((-2.0, 0, "red", "draining fast (-2 %/reading)"), (-0.5, 0, "orange", "draining slowly (-0.5)"), (0.0, 0, "green", "steady (0)"), (1.5, 1, "blue", "pump filling (+1.5)")):
    ax.plot(xs, [predict(MODEL, x, slope, pump) for x in xs], color=c, lw=1, label=lab)
ax.axhline(0.5, color="gray", ls=":", lw=0.7); ax.set_xlabel("Current level (%)"); ax.set_ylabel("P(empty soon)"); ax.legend(fontsize=5.5, frameon=False)
save("fig_model.png")


# ---- diagrams ----
def box(ax, x, y, w, h, txt, fc="#e8eef7", fs=6.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02", fc=fc, ec="black", lw=0.8)); ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs)
def arrow(ax, a, b, ls="-"): ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=8, lw=0.9, ls=ls, color="black"))

fig, ax = plt.subplots(figsize=(3.4, 2.9)); ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
box(ax, 0.1, 7.0, 2.9, 2.6, "Tank node\nsensor, pump FSM\nTinyML-lite\nA/B model slots", "#fdf2d9", 6)
box(ax, 3.55, 7.0, 2.9, 2.6, "Mosquitto\nbroker\nmTLS + ACL\nQoS 1, LWT", "#e3f3e3", 6)
box(ax, 7.0, 7.0, 2.9, 2.6, "OTA server\nsigns model\nupdates", "#fde3e3", 6)
box(ax, 7.0, 3.5, 2.9, 2.2, "Bridge\nMQTT -> DB", "#e8eef7", 6)
box(ax, 3.55, 3.5, 2.9, 2.2, "InfluxDB 2\ntime series", "#e8eef7", 6)
box(ax, 0.1, 3.5, 2.9, 2.2, "Grafana\ndashboard", "#f3e3f3", 6)
ax.add_patch(FancyArrowPatch((3.0, 8.3), (3.55, 8.3), arrowstyle="<|-|>", mutation_scale=8, lw=0.9, color="black"))
arrow(ax, (7.0, 8.3), (6.45, 8.3)); arrow(ax, (6.0, 7.0), (8.0, 5.7)); arrow(ax, (7.0, 4.6), (6.45, 4.6)); arrow(ax, (3.55, 4.6), (3.0, 4.6))
ax.text(3.28, 9.8, "TLS", fontsize=5.5, ha="center"); ax.text(6.72, 9.8, "signed", fontsize=5.5, ha="center", color="#aa0000")
ax.text(5, 1.6, "Telemetry: node -> broker -> bridge -> InfluxDB -> Grafana", fontsize=5.8, ha="center")
ax.text(5, 0.7, "OTA: OTA server -> broker -> node (verify, A/B switch)", fontsize=5.8, ha="center", color="#aa0000")
save("fig_arch.png")

fig, ax = plt.subplots(figsize=(3.4, 1.9)); ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.axis("off")
for x, n, c in [(1.7, "IDLE\npump OFF", "#d9f0d9"), (6, "FILLING\npump ON", "#d9e6f6"), (10.3, "FAULT\npump OFF", "#f6d9d9")]:
    ax.add_patch(Circle((x, 3), 1.5, fc=c, ec="black", lw=0.8)); ax.text(x, 3, n, ha="center", va="center", fontsize=6.5)
arrow(ax, (3.2, 3.6), (4.5, 3.6)); ax.text(3.85, 4.4, "level<20", fontsize=5.5, ha="center")
arrow(ax, (4.5, 2.4), (3.2, 2.4)); ax.text(3.85, 1.5, "level>=90", fontsize=5.5, ha="center")
arrow(ax, (7.5, 3.0), (8.8, 3.0)); ax.text(8.15, 3.7, "no rise /\ninvalid", fontsize=5.2, ha="center")
ax.annotate("", xy=(2.3, 1.55), xytext=(9.6, 1.55), arrowprops=dict(arrowstyle="-|>", ls="--", lw=0.8, connectionstyle="arc3,rad=-0.25"))
ax.text(6, 0.1, "10 valid readings (recovery)", fontsize=5.5, ha="center")
save("fig_fsm.png")

fig, ax = plt.subplots(figsize=(3.4, 2.3)); ax.set_xlim(0, 10); ax.set_ylim(0, 8); ax.axis("off")
box(ax, 0.2, 5.8, 2.6, 1.6, "OTA message\nv, model, sig", "#fde3e3", 6)
box(ax, 3.6, 5.8, 2.6, 1.6, "1. verify RSA\nsignature", "#e8eef7", 6); box(ax, 7.0, 5.8, 2.8, 1.6, "2. version >\ncurrent?", "#e8eef7", 6)
box(ax, 0.2, 2.8, 2.6, 1.6, "3. write to\nINACTIVE slot", "#e8eef7", 6); box(ax, 3.6, 2.8, 2.6, 1.6, "4. health\nself-test", "#e8eef7", 6)
box(ax, 7.0, 3.4, 2.8, 1.2, "5a. switch slot\n(applied)", "#d9f0d9", 6); box(ax, 7.0, 1.4, 2.8, 1.2, "5b. keep old slot\n(rolled back)", "#f6d9d9", 6)
arrow(ax, (2.8, 6.6), (3.6, 6.6)); arrow(ax, (6.2, 6.6), (7.0, 6.6)); arrow(ax, (8.4, 5.8), (1.5, 4.4)); arrow(ax, (2.8, 3.6), (3.6, 3.6))
arrow(ax, (6.2, 4.0), (7.0, 4.0)); arrow(ax, (6.2, 3.2), (7.0, 2.2))
ax.text(5, 0.5, "bad signature or old version -> rejected, nothing written", fontsize=5.5, ha="center", color="#aa0000")
save("fig_ota.png")

fig, ax = plt.subplots(figsize=(3.4, 1.5)); ax.set_xlim(0, 12); ax.set_ylim(0, 4); ax.axis("off")
for i, t in enumerate(["git push", "unit tests\n(pytest)", "train\nmodel", "make\ncerts", "compose\nvalidate"]):
    box(ax, 0.1 + i * 2.4, 1.1, 1.9, 1.8, t, "#e8eef7", 6)
    if i: arrow(ax, (0.1 + i * 2.4 - 0.5, 2.0), (0.1 + i * 2.4, 2.0))
save("fig_ci.png")

fig, ax = plt.subplots(figsize=(3.4, 2.2)); ax.set_xlim(0, 10); ax.set_ylim(0, 8); ax.axis("off")
box(ax, 3.2, 5.8, 3.6, 1.6, "Private CA\n(ca.crt)", "#eeeeee", 6.5)
box(ax, 0.1, 2.6, 2.8, 1.8, "node01\ncert CN=node01", "#fdf2d9", 6); box(ax, 3.6, 2.6, 2.8, 1.8, "Broker\ncert CN=mosquitto", "#e3f3e3", 6); box(ax, 7.1, 2.6, 2.8, 1.8, "bridge\ncert CN=bridge", "#e8eef7", 6)
for x in (1.5, 5.0, 8.5): arrow(ax, (5.0, 5.8), (x, 4.4), "--")
arrow(ax, (2.9, 3.5), (3.6, 3.5)); arrow(ax, (6.4, 3.5), (7.1, 3.5))
ax.text(5, 1.4, "both sides show a certificate signed by the same CA", fontsize=5.8, ha="center")
ax.text(5, 0.5, "ACL: node01 may write only aq/node01/*", fontsize=5.8, ha="center")
save("fig_mtls.png")
print("figures done")


# ---- sensitivity analyses (added for the report) ----
import fsm as fsm_mod
def sens_thresholds():
    rows = []
    for lo, hi in ((10, 80), (20, 80), (20, 90), (20, 95), (30, 90)):
        fsm_mod.LOW, fsm_mod.HIGH = lo, hi
        tank, f, mn, starts, on = Tank(3), PumpFSM(), 100, 0, 0
        prev = "IDLE"
        for t in range(3000):
            lv = tank.step(f.pump); f.update(lv)
            mn = min(mn, lv); on += f.pump
            if f.state == "FILLING" and prev != "FILLING": starts += 1
            prev = f.state
        rows.append({"low": lo, "high": hi, "starts": starts, "min_level": round(mn, 1), "pump_on_pct": round(100 * on / 3000, 1)})
    fsm_mod.LOW, fsm_mod.HIGH = 20.0, 90.0
    return rows

def sens_warning():
    rows = []
    for thr in (0.3, 0.5, 0.7, 0.9):
        tp = fp = 0; leads = []
        for seed in range(1, 6):
            tank, f, hist = Tank(seed), PumpFSM(), []
            warn_t, ticks, ps, states = None, [], [], []
            for t in range(3000):
                lv = tank.step(f.pump); f.update(lv)
                slope = (lv - hist[0]) / len(hist) if hist else 0.0
                hist.append(lv); hist = hist[-3:]
                ps.append(predict(MODEL, lv, slope, f.pump)); states.append(f.state)
            i = 1
            while i < len(ps):
                if ps[i] >= thr and ps[i - 1] < thr and states[i] == "IDLE":      # a new warning event
                    nxt = next((j for j in range(i, min(i + 30, len(ps))) if states[j] == "FILLING"), None)
                    if nxt is not None: tp += 1; leads.append(nxt - i)
                    else: fp += 1
                    i += 30
                else: i += 1
        rows.append({"threshold": thr, "warnings": tp + fp, "true": tp, "false": fp,
                     "precision": round(tp / (tp + fp), 3) if tp + fp else None, "mean_lead": round(sum(leads) / len(leads), 1) if leads else None})
    return rows

res["sens_thresholds"] = sens_thresholds(); res["sens_warning"] = sens_warning()
json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1)
print(json.dumps({k: res[k] for k in ("sens_thresholds", "sens_warning")}, indent=1))
