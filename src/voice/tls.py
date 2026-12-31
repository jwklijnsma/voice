"""HTTPS for phones on your own network, without a public certificate.

Phones only give a web page the microphone over https. `voice serve --https` makes a
small private certificate authority (once, in ~/.voice/tls) and a server certificate
for this machine's names and LAN addresses. Install the authority on the phone once
(the app links to /ca.crt) and the phone trusts the server from then on.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import logging
import socket
from pathlib import Path

log = logging.getLogger("voice.tls")

CA_NAME = "Voice local CA"


def local_names() -> tuple[list[str], list[str]]:
    """DNS names and IP addresses this machine is reachable on."""
    host = socket.gethostname()
    names = {"localhost", host, host.split(".")[0] + ".local"}
    ips = {"127.0.0.1", "::1"}
    try:
        # the address used for the default route = the LAN address
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(host, None):
            ips.add(info[4][0].split("%")[0])
    except OSError:
        pass
    return sorted(names), sorted(ips)


def lan_urls(port: int, scheme: str = "https") -> list[str]:
    _, ips = local_names()
    out = []
    for ip in ips:
        addr = ipaddress.ip_address(ip)
        if addr.is_loopback or addr.is_link_local or addr.version == 6:
            continue
        out.append(f"{scheme}://{ip}:{port}/")
    return out


def ensure(directory: Path, extra_hosts: list[str] | None = None) -> tuple[Path, Path, Path]:
    """Return (cert, key, ca_cert), creating them when missing or when the names changed."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    directory.mkdir(parents=True, exist_ok=True)
    ca_crt, ca_key = directory / "ca.crt", directory / "ca.key"
    crt, key = directory / "server.crt", directory / "server.key"
    now = dt.datetime.now(dt.timezone.utc)

    def write_key(path: Path, k) -> None:
        path.write_bytes(
            k.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        path.chmod(0o600)

    if ca_crt.exists() and ca_key.exists():
        ca = x509.load_pem_x509_certificate(ca_crt.read_bytes())
        ca_private = serialization.load_pem_private_key(ca_key.read_bytes(), None)
    else:
        log.info("creating a local certificate authority in %s", directory)
        ca_private = ec.generate_private_key(ec.SECP384R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"{CA_NAME} ({socket.gethostname()})")])
        ca = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(ca_private.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    key_cert_sign=True,
                    crl_sign=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_private.public_key()), critical=False)
            .sign(ca_private, hashes.SHA384())
        )
        write_key(ca_key, ca_private)
        ca_crt.write_bytes(ca.public_bytes(serialization.Encoding.PEM))

    names, ips = local_names()
    for h in extra_hosts or []:
        try:
            ipaddress.ip_address(h)
            ips.append(h)
        except ValueError:
            names.append(h)
    wanted = {*names, *ips}

    if crt.exists() and key.exists():
        cert = x509.load_pem_x509_certificate(crt.read_bytes())
        try:
            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            have = {
                *san.get_values_for_type(x509.DNSName),
                *(str(i) for i in san.get_values_for_type(x509.IPAddress)),
            }
        except x509.ExtensionNotFound:
            have = set()
        fresh = cert.not_valid_after_utc - now > dt.timedelta(days=30)
        # Older versions made P-256 keys; replace those. The authority stays, phones already trust it.
        strong = getattr(cert.public_key(), "key_size", 0) >= 384
        if wanted <= have and fresh and strong and cert.issuer == ca.subject:
            return crt, key, ca_crt

    log.info("creating a server certificate for %s", ", ".join(sorted(wanted)))
    private = ec.generate_private_key(ec.SECP384R1())
    san = x509.SubjectAlternativeName(
        [x509.DNSName(n) for n in sorted(set(names))]
        + [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(set(ips))]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, socket.gethostname())]))
        .issuer_name(ca.subject)
        .public_key(private.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        # Apple accepts at most 825 days for server certificates.
        .not_valid_after(now + dt.timedelta(days=800))
        .add_extension(san, critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()), critical=False)
        .sign(ca_private, hashes.SHA384())
    )
    write_key(key, private)
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return crt, key, ca_crt
