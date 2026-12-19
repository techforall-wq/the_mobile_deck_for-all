"""Certificat HTTPS auto-signé local (facultatif).

Safari n'autorise l'API Screen Wake Lock (garder l'écran allumé) que sur une page
sécurisée (https). Le compagnon sert donc aussi l'interface en https sur le port
suivant (8766 par défaut) avec un certificat généré localement. Safari affichera un
avertissement à accepter une fois.
"""
import datetime
import ipaddress
import json
import logging
import os
import ssl

log = logging.getLogger("nexus.certs")


def ensure_cert(folder, ips, host):
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        log.info("Module cryptography absent : HTTPS désactivé")
        return None
    cert_p, key_p, meta_p = (os.path.join(folder, n) for n in ("cert.pem", "key.pem", "cert.json"))
    want = sorted(set(ips) | {"127.0.0.1"})
    try:
        with open(meta_p, encoding="utf-8") as f:
            meta = json.load(f)
        if set(want) <= set(meta.get("ips", [])) and os.path.exists(cert_p) and os.path.exists(key_p):
            return _ctx(cert_p, key_p)
    except (OSError, ValueError):
        pass
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "NEXUS DECK local")])
    alt = [x509.DNSName("localhost")]
    if host:
        alt.append(x509.DNSName(host))
    alt += [x509.IPAddress(ipaddress.ip_address(i)) for i in want]
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=820))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    with open(key_p, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    with open(cert_p, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(meta_p, "w", encoding="utf-8") as f:
        json.dump({"ips": want}, f)
    return _ctx(cert_p, key_p)


def _ctx(cert_p, key_p):
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(cert_p, key_p)
    return ctx
