"""Retired compatibility entry point for the former privileged vault flow."""

from __future__ import annotations

import sys


def main() -> int:
    print(
        "The legacy vault initializer is retired. It cannot create service-role, "
        "provisioning-token, or AA_SERVICE_TOKEN vaults."
    )
    print(
        "Use scripts\\issue_factory_credential.ps1 at the secured factory station, "
        "then scripts\\provision_and_verify.ps1 on the final cabinet PC."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
