"""Committed, build-shipped PUBLIC cloud config for Arcade Assistant cabinets.

Single, durable source of truth for the two CLIENT-SAFE values a cabinet needs
to reach G&G Arcade's Supabase project:

  * ``SUPABASE_URL``              - the project API URL
  * ``SUPABASE_PUBLISHABLE_KEY``  - the modern ``sb_publishable_...`` key

Why this file exists
--------------------
The Supabase *publishable* key is designed to ship in clients; it is already
sent as the ``apikey`` header on every cabinet->cloud call. Historically the
cabinet resolved it from a per-clone ``.env``, which drifts: a sealed clone can
carry a stale legacy anon key that the live Edge Functions reject with
"Invalid publishable key", breaking enrollment and heartbeats. Committing the
current publishable key here makes drift impossible per-clone; rotating it is a
one-line change in this file plus a reseal/redeploy.

STRICT RULE
-----------
Publishable key ONLY. Never place a service-role key, device token, provisioning
token, or any other secret here. :func:`get_public_publishable_key` refuses to
return anything that is not a ``sb_publishable_...`` value, so a misconfigured or
privileged value can never leak from this public file into an ``apikey`` header.
"""

from __future__ import annotations

# Project zlkhsxacfyxsctqpvbsh (G&G Arcade). Both values below are client-safe.
SUPABASE_URL = "https://zlkhsxacfyxsctqpvbsh.supabase.co"

# Modern publishable key (Supabase key name "arcadeassistantaibackend").
# Client-safe by design; already shipped as the apikey header. NOT a secret.
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_bsRdmsHTB8EXXDpl8IgPJg_OnwVFh1g"

_PUBLISHABLE_PREFIX = "sb_publishable_"


def get_public_supabase_url() -> str:
    """Return the committed project API URL (``''`` if unset)."""
    return (SUPABASE_URL or "").strip().rstrip("/")


def get_public_publishable_key() -> str:
    """Return the committed publishable key.

    Returns ``''`` unless the configured value is a real ``sb_publishable_...``
    key, so a misconfigured or privileged value can never leak from this public
    file into an ``apikey`` header.
    """
    key = (SUPABASE_PUBLISHABLE_KEY or "").strip()
    if not key.startswith(_PUBLISHABLE_PREFIX):
        return ""
    return key
