# Historical Development Archive

Arcade Assistant keeps customer/runtime code, current build tooling, dry-run support, clone-readiness tooling, and active runbooks in this repository.

Historical development notes, stale handoffs, old generated evidence, local agent settings, and generated build artifacts that are not needed on the golden-drive working tree were moved to a private archive repository:

`ggarcade/Arcade-Assistant-Inside-Baseball`

The first archive manifest is:

`archives/2026-06-05-cleanup-v1/archive-manifest.json`

Restore rule: copy a file back from the archive path listed in the manifest to its original path, or revert the cleanup commit that removed the file from this repository.

This cleanup did not move LaunchBox, emulators, ROMs, LEDBlinky files, `.aa` runtime state, cabinet configs, source code, tests, prompts, current docs, or release-candidate tooling.
