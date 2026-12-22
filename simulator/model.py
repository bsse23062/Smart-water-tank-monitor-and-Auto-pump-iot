"""TinyML-lite model (logistic regression, 3 weights + bias) with A/B slots and signed OTA updates."""
import base64, json, math, os
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

FEATURES = 3   # x0=(level-50)/50, x1=slope/3 (% per reading), x2=pump (0/1)


def features(level, slope, pump):
    return [(level - 50.0) / 50.0, slope / 3.0, float(pump)]


def predict(model, level, slope, pump):
    """Probability that the tank will be below 20 % about 10 readings from now."""
    z = model["b"] + sum(w * x for w, x in zip(model["w"], features(level, slope, pump)))
    z = max(-60.0, min(60.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def health_check(model):
    """Self-test run on a NEW model before it is activated. Returns (ok, reason)."""
    try:
        w, b = model["w"], model["b"]
        if len(w) != FEATURES or not all(isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < 1000 for v in w + [b]):
            return False, "bad weights"
        if not predict(model, 95, 0.0, 0) < 0.5:
            return False, "full tank predicted as 'empty soon'"
        if not predict(model, 12, -2.0, 0) > 0.5:
            return False, "nearly empty draining tank not flagged"
        return True, "ok"
    except Exception as e:  # malformed payload must never crash the node
        return False, f"exception: {e}"


def canonical(version, model):
    return json.dumps({"version": version, "model": model}, sort_keys=True, separators=(",", ":")).encode()


def sign_update(private_key_pem_path, version, model):
    key = serialization.load_pem_private_key(open(private_key_pem_path, "rb").read(), password=None)
    sig = key.sign(canonical(version, model),
                   padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())
    return base64.b64encode(sig).decode()


def verify_update(public_key_pem_path, msg):
    try:
        pub = serialization.load_pem_public_key(open(public_key_pem_path, "rb").read())
        pub.verify(base64.b64decode(msg["sig"]), canonical(msg["version"], msg["model"]),
                   padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())
        return True
    except Exception:
        return False


class ModelStore:
    """Two slots (A and B). 'active' always points to a slot that passed the health check."""

    def __init__(self, directory, factory_model):
        self.dir = directory
        os.makedirs(directory, exist_ok=True)
        if not os.path.exists(self._active_file()):
            self._write_slot("A", factory_model)
            self._set_active("A")

    def _active_file(self): return os.path.join(self.dir, "active.txt")
    def _slot_file(self, s): return os.path.join(self.dir, f"slot_{s}.json")
    def _write_slot(self, s, m): json.dump(m, open(self._slot_file(s), "w"))
    def _set_active(self, s): open(self._active_file(), "w").write(s)

    @property
    def active_slot(self): return open(self._active_file()).read().strip()
    @property
    def model(self): return json.load(open(self._slot_file(self.active_slot)))

    def apply_update(self, pub_key_path, msg):
        """Returns (result, version). result in applied | rejected_signature | rejected_version | rolled_back | rejected_format"""
        try:
            version, new_model = int(msg["version"]), msg["model"]
            msg["sig"]
        except Exception:
            return "rejected_format", -1
        if not verify_update(pub_key_path, msg):
            return "rejected_signature", version
        if version <= int(self.model.get("version", 0)):
            return "rejected_version", version          # blocks replay / downgrade
        new_model = dict(new_model, version=version)
        inactive = "B" if self.active_slot == "A" else "A"
        self._write_slot(inactive, new_model)             # 1. write to the INACTIVE slot
        ok, _ = health_check(new_model)                   # 2. self-test
        if not ok:
            return "rolled_back", version                 # active slot never changed
        self._set_active(inactive)                        # 3. atomically switch
        return "applied", version
