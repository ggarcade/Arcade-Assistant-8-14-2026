"""Shared Pacto / XInput identity rules — single source of truth.

The "Pacto encoder boards spoof an Xbox/XInput VID/PID" reality used to be
encoded across four files: ``usb_detector``, ``routers/chuck_hardware``,
``routers/wizard_mapping``, and ``services/chuck/ai``. They drifted in subtle
ways (one missed ``pactotech``, another missed ``paxco``, normalization
rounded differently). This module is the only place those rules live now.

Adding a new Pacto SKU
----------------------
1. Add its VID/PID to ``SPOOFED_XINPUT_VID_PIDS`` if it spoofs XInput, or
   to ``PACTO_NATIVE_VID_PIDS`` if it is the board's own native descriptor.
2. Add the lowercase identity token prefix to ``PACTO_TOKEN_PREFIXES`` if
   the new SKU's product string introduces a new family token.
3. Add the model code to ``PACTO_XINPUT_BOARD_TYPES`` if the input detection
   service should fall back to the generic XInput capture path for it.
4. Extend ``detect_pacto_model`` with a new model-string branch.

Sibling location (``services/pacto_identity.py``) is intentional — placing
this inside the ``chuck`` package would create an import cycle with
``services/chuck/detection.py``, which already imports from ``usb_detector``.
"""

from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, Iterable, Optional


# ---------------------------------------------------------------------------
# Identity tables — single source of truth
# ---------------------------------------------------------------------------

# VID/PID pairs that present as XInput descriptors but are actually Pacto
# encoder boards. Stored as normalized "vvvv:pppp" lowercase strings.
SPOOFED_XINPUT_VID_PIDS: FrozenSet[str] = frozenset({
    "045e:028e",  # Xbox 360 wired XInput descriptor
    "045e:02ea",  # Xbox One XInput descriptor
})

# Token prefixes used to identify a Pacto board from product/manufacturer
# strings. Token-prefix matching avoids false positives like "compactor"
# while still catching ``pacto``, ``pactotech``, ``pacto-tech``,
# ``pacto_2000t``, ``paxco``, etc.
PACTO_TOKEN_PREFIXES: FrozenSet[str] = frozenset({
    "pacto",     # covers pacto, pactotech, pacto_2000t, pacto-tech, ...
    "paxco",     # legacy alias seen in older firmware product strings
    "pacdrive",  # legacy Ultimarc PacDrive identifier still present in
                 # older saved controls.json files; was previously only
                 # recognized by wizard_mapping, missing from chuck/ai
                 # and usb_detector — Wave 2 unifies the set.
})

# board_type values whose input capture must run through the generic XInput
# path, NOT the PactoTech keyboard-mode driver.
PACTO_XINPUT_BOARD_TYPES: FrozenSet[str] = frozenset({
    "pacto_2000t",
    "pacto_4000t",
    "standalone_xinput",
})

# Native (non-spoofed) USB faces of Pacto encoder boards. The same physical
# board that spoofs 045e:028e in XInput mode enumerates as this pair on its
# raw HID/keyboard face, with a generic Windows product string ("USB Input
# Device") that carries no Pacto token — so identity must key off the exact
# VID/PID pair. Evidence (golden cabinet, 2026-07-22): the operator
# declaration binding ``pacto_paxco_2000t`` was saved against d209:15a1.
# Exact pairs only — d209 is Ultimarc's VID and other d209 products are
# genuine Ultimarc boards, never Pacto faces.
PACTO_NATIVE_VID_PIDS: FrozenSet[str] = frozenset({
    "d209:15a1",  # PactoTech 2000T raw HID/keyboard-mode face
})

# Fields scanned when building a board's identity haystack for token search.
_IDENTITY_FIELDS = (
    "name",
    "board_name",
    "board_type",
    "vendor",
    "manufacturer",
    "manufacturer_string",
    "product_string",
)

_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

def normalize_vid_pid(vid: Any, pid: Any) -> Optional[str]:
    """Canonical VID/PID pair: lowercase 4-digit hex, colon-separated.

    Returns ``None`` if either component is missing or cannot be cleaned.
    """
    if not vid or not pid:
        return None
    v = str(vid).lower().replace("0x", "").strip()
    p = str(pid).lower().replace("0x", "").strip()
    if not v or not p:
        return None
    return f"{v.zfill(4)}:{p.zfill(4)}"


# ---------------------------------------------------------------------------
# Identity matching
# ---------------------------------------------------------------------------

def build_identity_haystack(board: Dict[str, Any]) -> str:
    """Lowercase concatenation of identity-bearing fields for token search."""
    if not isinstance(board, dict):
        return ""
    return " ".join(str(board.get(key) or "") for key in _IDENTITY_FIELDS).lower()


def _tokenize(haystack: str) -> Iterable[str]:
    return (token for token in _TOKEN_SPLIT_RE.split(haystack) if token)


def looks_like_pacto(board: Dict[str, Any]) -> bool:
    """True if any identity field token matches a Pacto family prefix.

    Token-prefix matching prevents flat substring false positives like
    "compactor" or "subpacton".
    """
    haystack = build_identity_haystack(board)
    if not haystack:
        return False
    for token in _tokenize(haystack):
        for prefix in PACTO_TOKEN_PREFIXES:
            if token.startswith(prefix):
                return True
    return False


def is_pacto_name(name: Optional[str]) -> bool:
    """True if a friendly board name carries a Pacto family token.

    Lighter-weight variant of :func:`looks_like_pacto` for code paths that
    only have a single string instead of a full board dict.
    """
    if not name:
        return False
    for token in _tokenize(name.lower()):
        for prefix in PACTO_TOKEN_PREFIXES:
            if token.startswith(prefix):
                return True
    return False


def is_spoofed_xinput_vid_pid(vid: Any, pid: Any) -> bool:
    """True if the raw VID/PID is in the spoofed XInput set."""
    return normalize_vid_pid(vid, pid) in SPOOFED_XINPUT_VID_PIDS


def is_spoofed_xinput_pacto(name: Optional[str], vid: Any, pid: Any) -> bool:
    """True when a board has been promoted to a Pacto name AND its raw
    VID/PID is the XInput spoof set. Used to subordinate the Microsoft
    descriptor under the friendly Pacto name in operator-facing surfaces.
    """
    if not is_spoofed_xinput_vid_pid(vid, pid):
        return False
    return is_pacto_name(name)


def is_pacto_xinput_board_type(board_type: Optional[str]) -> bool:
    """True if a saved ``board_type`` belongs to the Pacto-XInput set."""
    if not board_type:
        return False
    return str(board_type).lower() in PACTO_XINPUT_BOARD_TYPES


def is_pacto_native_vid_pid(vid: Any, pid: Any) -> bool:
    """True if the raw VID/PID is a known native Pacto board face."""
    return normalize_vid_pid(vid, pid) in PACTO_NATIVE_VID_PIDS


def has_pacto_evidence(board: Dict[str, Any]) -> bool:
    """True when a board dict carries POSITIVE Pacto-family evidence.

    Positive means a Pacto identity token in any identity field or a known
    native Pacto VID/PID. A spoofed-XInput VID/PID alone is deliberately NOT
    evidence — 045e:028e could be any customer's Xbox pad, and treating it
    as family would let a random gamepad impersonate the cabinet encoder.
    """
    if not isinstance(board, dict):
        return False
    if looks_like_pacto(board):
        return True
    return is_pacto_native_vid_pid(board.get("vid"), board.get("pid"))


def same_encoder_family(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """True when two board records describe the same physical encoder family.

    Face-invariance primitive for saved-vs-live reconciliation: one physical
    Pacto board legitimately enumerates under different identities per boot
    or mode (native d209:15a1 HID face, spoofed 045e:028e XInput face, the
    topology-promoted logical board). Matching requires BOTH sides to carry
    positive Pacto evidence (see :func:`has_pacto_evidence`), so a Brook
    board, a bare Xbox pad, or any unknown device still mismatches and the
    operator is asked to re-teach — mismatch stays the fail-safe direction.
    """
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    a_pair = normalize_vid_pid(a.get("vid"), a.get("pid"))
    b_pair = normalize_vid_pid(b.get("vid"), b.get("pid"))
    if a_pair and b_pair and a_pair == b_pair:
        return True
    return has_pacto_evidence(a) and has_pacto_evidence(b)


def detect_pacto_model(board: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Identify the Pacto board model from product string tokens.

    Returns a dict with ``name``, ``vendor``, ``board_type``, and (when
    known) ``players`` if a Pacto model is recognized, otherwise ``None``.
    Used by ``usb_detector._apply_arcade_identity_hints`` to promote spoofed
    XInput descriptors into their real Pacto identity. The board dict need
    not have a Pacto identity token already — promotion can fire on either
    a token match OR a spoofed-VID/PID match.
    """
    haystack = build_identity_haystack(board)
    has_pacto_token = looks_like_pacto(board)
    has_spoofed_vid = is_spoofed_xinput_vid_pid(board.get("vid"), board.get("pid"))
    has_native_vid = is_pacto_native_vid_pid(board.get("vid"), board.get("pid"))
    if not (has_pacto_token or has_spoofed_vid or has_native_vid):
        return None

    if "4000t" in haystack:
        return {
            "name": "Pacto Tech 4000T",
            "vendor": "Pacto Tech",
            "board_type": "Pacto_4000T",
            "players": 4,
        }
    if "2000t" in haystack:
        return {
            "name": "Pacto Tech 2000T",
            "vendor": "Pacto Tech",
            "board_type": "Pacto_2000T",
            "players": 2,
        }
    if has_native_vid:
        # Native HID/keyboard-mode face: promote the identity but NOT into the
        # XInput board_type set — capture on this face is keyboard-path.
        return {
            "name": "Pacto Tech Encoder",
            "vendor": "Pacto Tech",
            "board_type": "Pacto_Native",
        }
    if has_pacto_token:
        return {
            "name": "Pacto Tech XInput Encoder",
            "vendor": "Pacto Tech",
            "board_type": "Standalone_XInput",
        }
    return None
