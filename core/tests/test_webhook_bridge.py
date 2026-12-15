import hashlib
import hmac

from elonman.plugins.webhook_bridge import signature_header


def test_signature_known_vector():
    secret = "whsec_test"
    t = 1700000000
    body = b'{"job":"hello","heard":"salut","ts":"2023-11-14T22:13:20Z"}'
    got = signature_header(secret, t, body)
    expected_mac = hmac.new(
        secret.encode(), f"{t}.".encode() + body, hashlib.sha256
    ).hexdigest()
    assert expected_mac == "9a6e79f6c957a104ccf20fc1b8aceb49558eaee755fdb0c4816d510d6dfb2f05"
    assert got == f"t={t},v1={expected_mac}"
    assert got.startswith("t=1700000000,v1=")
    assert "," in got and got.split(",", 1)[1].startswith("v1=")
