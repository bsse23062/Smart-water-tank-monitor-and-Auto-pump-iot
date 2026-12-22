"""Security tests T2-T4 against the running broker (start Docker first).
Usage (project root):  python scripts/security_tests.py
T2 no client certificate      -> must be refused
T3 certificate from other CA  -> must be refused
T4 node02 writes to node01's topic -> must NOT reach the subscriber; node02's own topic must arrive"""
import json, os, subprocess, sys, tempfile, threading, time
import paho.mqtt.client as mqtt

HOST, PORT, CERTS = "localhost", 8883, "certs"


def client(cid, ca, cert=None, key=None):
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
    c.tls_set(ca_certs=ca, certfile=cert, keyfile=key)
    return c


def can_connect(c):
    ok = threading.Event()
    c.on_connect = lambda cl, u, f, rc, p=None: ok.set() if getattr(rc, "is_failure", rc != 0) is False or rc == 0 else None
    try:
        c.connect(HOST, PORT, 10); c.loop_start()
    except Exception:
        return False
    r = ok.wait(4); c.loop_stop(); c.disconnect()
    return r


results = []
def report(name, passed, detail=""):
    results.append(passed); print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}")

# T2
report("T2 connection without client certificate is refused", not can_connect(client("t2", f"{CERTS}/ca.crt")))
# T3
evil = tempfile.mkdtemp()
subprocess.run([sys.executable, "scripts/make_certs.py", evil], check=True, capture_output=True)
report("T3 certificate from a foreign CA is refused", not can_connect(client("t3", f"{CERTS}/ca.crt", f"{evil}/node01.crt", f"{evil}/node01.key")))
# T4
got = []
sub = client("t4sub", f"{CERTS}/ca.crt", f"{CERTS}/bridge.crt", f"{CERTS}/bridge.key")
sub.on_connect = lambda c, u, f, rc, p=None: c.subscribe("aq/#", 1)
sub.on_message = lambda c, u, m: got.append((m.topic, m.payload.decode()))
sub.connect(HOST, PORT, 10); sub.loop_start(); time.sleep(1.5)
pub = client("node02", f"{CERTS}/ca.crt", f"{CERTS}/node02.crt", f"{CERTS}/node02.key")
pub.connect(HOST, PORT, 10); pub.loop_start(); time.sleep(1)
pub.publish("aq/node01/telemetry", "SPOOF", qos=1).wait_for_publish(5)
pub.publish("aq/node02/telemetry", "LEGIT", qos=1).wait_for_publish(5)
time.sleep(2); pub.loop_stop(); sub.loop_stop()
report("T4a spoofed message to node01's topic is NOT delivered", not any(p == "SPOOF" for _, p in got))
report("T4b node02's message to its own topic IS delivered", any(p == "LEGIT" for _, p in got))
print("\nALL PASSED" if all(results) else "\nSOME FAILED")
sys.exit(0 if all(results) else 1)
