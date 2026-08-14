import logging
import sys

from backend.app import _SensitiveValueFilter, _install_sensitive_value_filter


def test_sensitive_filter_redacts_jwt_query_and_payload_tokens():
    jwt = "eyJheader.payload.signature"
    message = (
        f"connect?apikey={jwt} payload={{\"access_token\":\"{jwt}\"}} "
        f"Authorization: Bearer {jwt}"
    )

    redacted = _SensitiveValueFilter.redact(message)

    assert jwt not in redacted
    assert redacted.count("[REDACTED]") == 3


def test_sensitive_filter_redacts_opaque_supabase_secret():
    value = "sb_" + "secret_" + "this_must_not_reach_disk"

    assert value not in _SensitiveValueFilter.redact(f"apikey={value}")


def test_sensitive_filter_redacts_authorization_and_provider_secrets():
    authorization = "Basic dXNlcjpwYXNzd29yZA=="
    provider_key = "sk-" + "ant-" + "this_is_a_long_fake_provider_key"

    redacted = _SensitiveValueFilter.redact(
        f'{{"authorization":"{authorization}","api_key":"{provider_key}"}}'
    )

    assert authorization not in redacted
    assert provider_key not in redacted
    assert redacted.count("[REDACTED]") == 2


def test_sensitive_filter_sanitizes_formatted_runtime_record_and_exception():
    value = "sb_" + "secret_" + "runtime_value_must_not_reach_disk"
    filter_instance = _SensitiveValueFilter()

    try:
        raise RuntimeError(f"provider rejected apikey={value}")
    except RuntimeError:
        record = logging.LogRecord(
            name="aa.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="request failed with access_token=%s",
            args=(value,),
            exc_info=sys.exc_info(),
        )

    assert filter_instance.filter(record) is True
    assert value not in record.getMessage()
    assert record.args == ()
    assert record.exc_text is not None
    assert value not in record.exc_text


def test_sensitive_filter_installation_is_idempotent():
    _install_sensitive_value_filter()
    _install_sensitive_value_filter()

    startup_logger = logging.getLogger("aa.startup")
    installed = [
        item
        for item in startup_logger.filters
        if isinstance(item, _SensitiveValueFilter)
    ]

    assert len(installed) == 1
