from backend.app import _SensitiveValueFilter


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
    value = "sb_secret_this_must_not_reach_disk"

    assert value not in _SensitiveValueFilter.redact(f"apikey={value}")
