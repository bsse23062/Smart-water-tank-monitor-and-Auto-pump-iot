"""Simulated IoT tank node: sensor -> FSM -> TinyML-lite -> mTLS MQTT, with offline buffer, LWT and signed A/B OTA."""
import argparse, json, math, os, queue, random, ssl, time
from collections import deque
import paho.mqtt.client as mqtt
from fsm import PumpFSM, STATE_CODE
from model import ModelStore, predict


class Tank:
    """Very small physics model: household usage drains the tank, the pump fills it."""
    def __init__(self, seed=None):
        self.level, self.burst, self.r = 85.0, 0, random.Random(seed)
    def step(self, pump, dryrun=False):
        if self.burst == 0 and self.r.random() < 0.02: self.burst = 15       # e.g. a shower / washing machine
        use = self.r.uniform(0.10, 0.35) + (0.8 if self.burst else 0.0)
        self.burst = max(0, self.burst - 1)
        fill = 1.2 if (pump and not dryrun) else 0.0
        self.level = max(0.0, min(100.0, self.level - use + fill))
        return self.level


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="node01"); ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=8883); ap.add_argument("--certs", default="../certs")
    ap.add_argument("--period", type=float, default=1.0, help="seconds between readings")
    ap.add_argument("--model", default="model.json", help="factory model (version 1)")
    ap.add_argument("--state-dir", default="state"); ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--inject", choices=["none", "dryrun", "glitch"], default="none",
                    help="fault injection: dryrun = pump runs but tank does not fill; glitch = random invalid sensor values")
    ap.add_argument("--inject-after", type=int, default=60, help="tick at which dryrun starts")
    ap.add_argument("--max-ticks", type=int, default=0, help="stop after N readings (0 = run forever)")
    a = ap.parse_args()

    topic, status, otat, ota_status = (f"aq/{a.id}/telemetry", f"aq/{a.id}/status", f"aq/{a.id}/ota", f"aq/{a.id}/ota_status")
    store = ModelStore(os.path.join(a.state_dir, a.id), json.load(open(a.model)))
    pub_key = os.path.join(a.certs, "ota_public.pem")
    inbox = queue.Queue()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=a.id)
    c.tls_set(ca_certs=f"{a.certs}/ca.crt", certfile=f"{a.certs}/{a.id}.crt", keyfile=f"{a.certs}/{a.id}.key")
    c.will_set(status, "offline", qos=1, retain=True)                        # Last Will
    c.on_connect = lambda cl, u, f, rc, p=None: (cl.subscribe(otat, qos=1), print("connected to broker"))
    c.on_message = lambda cl, u, m: inbox.put(m.payload)
    c.connect_async(a.host, a.port, keepalive=10); c.loop_start()

    fsm, tank, buf, hist, t = PumpFSM(), Tank(a.seed), deque(maxlen=500), deque(maxlen=3), 0
    was_online = False
    try:
        while True:
            t += 1
            while not inbox.empty():                                          # ---- OTA handling
                try: msg = json.loads(inbox.get().decode())
                except Exception: msg = {}
                result, ver = store.apply_update(pub_key, msg)
                print(f"OTA update v{ver}: {result} (active slot {store.active_slot}, model v{store.model['version']})")
                c.publish(ota_status, json.dumps({"result": result, "version": ver, "active_version": store.model["version"]}), qos=1)
            level = tank.step(fsm.pump, dryrun=(a.inject == "dryrun" and t >= a.inject_after))
            reading = level
            if a.inject == "glitch" and random.random() < 0.03: reading = random.choice([None, float("nan"), -1.0, 255.0])
            state = fsm.update(reading)
            slope = (level - hist[0]) / len(hist) if hist else 0.0
            hist.append(level)
            prob = predict(store.model, level, slope, fsm.pump)
            buf.append(json.dumps({"seq": t, "ts": round(time.time(), 2), "level": None if reading is None or reading != reading else round(reading, 2),
                                   "state": state, "state_code": STATE_CODE[state], "pump": fsm.pump,
                                   "empty_prob": round(prob, 3), "model_ver": store.model["version"]}))
            online = c.is_connected()
            if online and not was_online: c.publish(status, "online", qos=1, retain=True)
            was_online = online
            while buf and c.is_connected(): c.publish(topic, buf.popleft(), qos=1)
            print(f"t={t:4d} level={level:6.1f}% state={state:7s} pump={fsm.pump} empty_soon={prob:.2f} model=v{store.model['version']}"
                  + ("" if online else f"  [OFFLINE, buffered={len(buf)}]"))
            if a.max_ticks and t >= a.max_ticks: break
            time.sleep(a.period)
    except KeyboardInterrupt:
        pass
    time.sleep(0.5); c.loop_stop()


if __name__ == "__main__":
    main()
