"""Edge bridge: subscribes to MQTT over mTLS and stores every message in InfluxDB."""
import json, os, ssl


def to_point(topic, payload):
    """Pure function (unit-tested): MQTT message -> (measurement, tags, fields) or None."""
    try:
        _, node, kind = topic.split("/")
    except ValueError:
        return None
    text = payload.decode() if isinstance(payload, (bytes, bytearray)) else str(payload)
    if kind == "status":
        return "status", {"node": node}, {"online": 1 if text == "online" else 0}
    try:
        d = json.loads(text)
    except ValueError:
        return None
    if kind == "telemetry":
        f = {"pump": int(d["pump"]), "state_code": int(d["state_code"]), "empty_prob": float(d["empty_prob"]),
             "model_ver": int(d["model_ver"])}
        if d.get("level") is not None: f["level"] = float(d["level"])
        return "tank", {"node": node}, f
    if kind == "ota_status":
        return "ota", {"node": node, "result": str(d["result"])}, {"version": int(d["version"]), "active_version": int(d["active_version"])}
    return None


if __name__ == "__main__":
    import paho.mqtt.client as mqtt
    from influxdb_client import InfluxDBClient, Point
    from influxdb_client.client.write_api import SYNCHRONOUS
    db = InfluxDBClient(url=os.environ["INFLUX_URL"], token=os.environ["INFLUX_TOKEN"], org=os.environ["INFLUX_ORG"])
    w, BUCKET = db.write_api(write_options=SYNCHRONOUS), os.environ["INFLUX_BUCKET"]

    def on_connect(c, u, f, rc, p=None):
        print("bridge connected to broker:", rc)
        c.subscribe([("aq/+/telemetry", 1), ("aq/+/status", 1), ("aq/+/ota_status", 1)])

    def on_message(c, u, m):
        r = to_point(m.topic, m.payload)
        if not r: return
        meas, tags, fields = r
        p = Point(meas)
        for k, v in tags.items(): p = p.tag(k, v)
        for k, v in fields.items(): p = p.field(k, v)
        try: w.write(BUCKET, record=p)
        except Exception as e: print("influx write failed:", e)

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="bridge", clean_session=False)   # persistent session: no loss while bridge restarts
    c.tls_set("/certs/ca.crt", "/certs/bridge.crt", "/certs/bridge.key")
    c.on_connect, c.on_message = on_connect, on_message
    c.connect(os.environ.get("MQTT_HOST", "mosquitto"), 8883, 30); c.loop_forever()
