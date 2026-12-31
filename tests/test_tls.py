import ipaddress

from cryptography import x509

from voice import tls


def test_creates_ca_and_server_cert(tmp_path):
    crt, key, ca = tls.ensure(tmp_path, ["voice.lan", "192.168.1.30"])
    assert crt.exists() and key.exists() and ca.exists()
    assert oct(key.stat().st_mode & 0o777) == "0o600"
    cert = x509.load_pem_x509_certificate(crt.read_bytes())
    authority = x509.load_pem_x509_certificate(ca.read_bytes())
    assert cert.issuer == authority.subject
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "voice.lan" in san.get_values_for_type(x509.DNSName)
    assert "localhost" in san.get_values_for_type(x509.DNSName)
    assert ipaddress.ip_address("192.168.1.30") in san.get_values_for_type(x509.IPAddress)
    # Apple: server certificates may live at most 825 days
    assert (cert.not_valid_after_utc - cert.not_valid_before_utc).days <= 825
    assert authority.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    # the authority public key verifies the server certificate
    cert.verify_directly_issued_by(authority)


def test_reuses_certs_and_renews_for_new_names(tmp_path):
    crt, _, ca = tls.ensure(tmp_path)
    first, ca_first = crt.read_bytes(), ca.read_bytes()
    crt, _, ca = tls.ensure(tmp_path)
    assert crt.read_bytes() == first  # nothing changed
    crt, _, ca = tls.ensure(tmp_path, ["new-name.lan"])
    assert crt.read_bytes() != first  # new server certificate...
    assert ca.read_bytes() == ca_first  # ...from the same authority, so phones keep trusting it


def test_lan_urls_skip_loopback():
    for url in tls.lan_urls(8765):
        assert "127.0.0.1" not in url and url.startswith("https://")


def test_replaces_a_p256_server_cert_but_keeps_the_authority(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import ec

    with monkeypatch.context() as m:
        m.setattr(ec, "SECP384R1", ec.SECP256R1)  # what older versions made
        crt, _, ca = tls.ensure(tmp_path)
    assert x509.load_pem_x509_certificate(crt.read_bytes()).public_key().key_size == 256
    ca_first = ca.read_bytes()
    crt, _, ca = tls.ensure(tmp_path)
    assert x509.load_pem_x509_certificate(crt.read_bytes()).public_key().key_size == 384
    assert ca.read_bytes() == ca_first
