"""OTA publisher: signs a model update and sends it to a node over mTLS MQTT.
  python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 2            (good update)
  python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 3 --tamper   (bad signature -> rejected)
  python ota/ota_server.py --node node01 --model simulator/model_v2.json --version 4 --bad      (signed but broken -> rollback)"""
import argparse, json, ssl, sys, time, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "simulator"))
import paho.mqtt.client as mqtt
from model import sign_update

ap = argparse.ArgumentParser()
ap.add_argument("--node", default="node01"); ap.add_argument("--model", required=True)
ap.add_argument("--version", type=int, required=True); ap.add_argument("--certs", default="certs")
ap.add_argument("--host", default="localhost"); ap.add_argument("--port", type=int, default=8883)
ap.add_argument("--tamper", action="store_true"); ap.add_argument("--bad", action="store_true")
a = ap.parse_args()

model = {k: v for k, v in json.load(open(a.model)).items() if k in ("w", "b")}
if a.bad:
    model = {"w": [-w for w in model["w"]], "b": -model["b"]}      # inverted weights: valid JSON, wrong behaviour
sig = sign_update(os.path.join(a.certs, "ota_signing.key"), a.version, model)
if a.tamper:
    model["b"] += 1.0                                              # change content AFTER signing
msg = json.dumps({"version": a.version, "model": model, "sig": sig})

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ota")
c.tls_set(ca_certs=f"{a.certs}/ca.crt", certfile=f"{a.certs}/ota.crt", keyfile=f"{a.certs}/ota.key")
c.connect(a.host, a.port, 30); c.loop_start()
info = c.publish(f"aq/{a.node}/ota", msg, qos=1); info.wait_for_publish(10)
print(f"sent OTA v{a.version} to {a.node} ({'tampered' if a.tamper else 'broken' if a.bad else 'good'})")
time.sleep(1); c.loop_stop()
