import logging

from app.security import REDACTED, RedactingFilter, hash_password, redact_mapping, redact_text, verify_password


def test_redact_text_variants():
    for s in ['password=hunter2', 'password: hunter2', '{"password": "hunter2"}', "token='abc hunter2'"]:
        out = redact_text(s)
        assert "hunter2" not in out and REDACTED in out


def test_redact_mapping_nested():
    out = redact_mapping({"user": "a", "password": "x", "nested": {"api_token": "y", "ok": 1}})
    assert out == {"user": "a", "password": REDACTED, "nested": {"api_token": REDACTED, "ok": 1}}


def test_logging_filter_scrubs_messages(caplog):
    logger = logging.getLogger("cyberauth.test")
    logger.addFilter(RedactingFilter())
    with caplog.at_level(logging.INFO, logger="cyberauth.test"):
        logger.info("login attempt password=%s user=%s", "hunter2", "bob")
        logger.info("payload %s", 'password="topsecret"')
    text = caplog.text
    assert "hunter2" not in text and "topsecret" not in text and "user=bob" in text


def test_password_hashing_roundtrip():
    salt, digest = hash_password("pw", 10_000)
    assert verify_password("pw", salt, digest, 10_000)
    assert not verify_password("nope", salt, digest, 10_000)
