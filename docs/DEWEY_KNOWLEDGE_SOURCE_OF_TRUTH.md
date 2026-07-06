# Dewey Knowledge Source Of Truth

Date: 2026-06-26

## Decision

Dewey's knowledge-base coverage must be built from:

`W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions`

This folder is the most complete Dewey knowledge set available for the Arcade Assistant project. System-by-system Dewey work should treat this archive as the primary source for knowledge coverage, media availability, platform/system breadth, and local archive truth.

## Role Of LaunchBox

LaunchBox remains useful for runtime and cabinet facts:

- Which ROMs are actually installed and playable.
- Game launch metadata.
- Supplemental title/platform metadata when it agrees with the Dewey archive.
- Runtime state, active game context, and playability diagnostics.

LaunchBox must not define Dewey's total knowledge coverage. The installed ROM set is intentionally incomplete, so using LaunchBox as Dewey's primary knowledge base would make Dewey falsely narrow.

## Working Rule

For Dewey knowledge-base expansion:

- Use the Dewey artwork/knowledge archive as the primary corpus.
- Use LaunchBox as a secondary playable-library/runtime layer.
- If the Dewey archive contains a platform/title but LaunchBox does not, Dewey may know about it but must not claim it is playable unless a playable LaunchBox record exists.
- If LaunchBox lacks an item, that is not proof Dewey lacks knowledge of it.
- If the archive lacks exact local media, Dewey should say that exact local asset is missing instead of substituting wrong media.

## Carry Forward

Every system-by-system Dewey pass should preserve this split:

`Dewey archive = knowledge coverage`

`LaunchBox = installed/playable runtime coverage`

