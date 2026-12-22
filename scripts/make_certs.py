"""Create a private CA, a broker certificate, client certificates and an OTA signing key pair.
Works on Windows/Mac/Linux (needs only: python -m pip install cryptography).
Usage:  python scripts/make_certs.py            -> certs/ folder"""
import datetime, ipaddress, os, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

OUT = sys.argv[1] if len(sys.argv) > 1 else "certs"
CLIENTS = ["bridge", "node01", "node02", "ota"]
os.makedirs(OUT, exist_ok=True)
now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
end = now + datetime.timedelta(days=365)


def newkey(): return rsa.generate_private_key(public_exponent=65537, key_size=2048)
def name(cn): return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
def save_key(k, fn): open(os.path.join(OUT, fn), "wb").write(k.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
def save_cert(c, fn): open(os.path.join(OUT, fn), "wb").write(c.public_bytes(serialization.Encoding.PEM))


ca_key = newkey()
ca = (x509.CertificateBuilder().subject_name(name("WaterTank-CA")).issuer_name(name("WaterTank-CA"))
      .public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(end)
      .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
      .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
      .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
      .sign(ca_key, hashes.SHA256()))
save_cert(ca, "ca.crt"); save_key(ca_key, "ca.key")


def issue(cn, fn, server=False):
    k = newkey()
    b = (x509.CertificateBuilder().subject_name(name(cn)).issuer_name(ca.subject).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(end)
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
         .add_extension(x509.KeyUsage(True, False, True, False, False, False, False, False, False), critical=True)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()), critical=False)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False))
    if server:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName("mosquitto"), x509.DNSName("localhost"),
                                                         x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
    save_cert(b.sign(ca_key, hashes.SHA256()), fn + ".crt"); save_key(k, fn + ".key")


issue("mosquitto", "server", server=True)
for c in CLIENTS: issue(c, c)            # the certificate CN becomes the MQTT username (used by the ACL)
sk = newkey(); save_key(sk, "ota_signing.key")
open(os.path.join(OUT, "ota_public.pem"), "wb").write(sk.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
print("OK: certificates written to", os.path.abspath(OUT))
