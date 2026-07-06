# Log Noise Classification - 2026-06-08

This file classifies recurring Arcade Assistant startup/runtime messages for
appliance triage. The rule is simple: expected degraded states must be visible
to Doc/System Health and must not be hidden as success; true failures block the
release or require an explicit waiver.

| Signal | Classification | Operator Meaning | Required Handling |
|---|---|---|---|
| Supabase realtime timeout | Degraded when local play still works; failure if Fleet heartbeat/command sync is required and unreachable | Cloud sync is unavailable or slow, but local cabinet features may continue | Doc/Fleet should show cloud sync degraded; command receive cannot be claimed ready until a successful heartbeat/command poll is recorded |
| LED pipe unavailable | Degraded if no LED hardware is attached; blocked for Blinky proof lane | Native LEDBlinky/PacDrive/LED-Wiz output is not available | Blinky must show missing hardware or pipe evidence; no ready status without real output or an explicit physical waiver |
| USB backend unavailable | Degraded in office/dev without hardware access; blocked for Chuck/Gunner proof lanes when hardware is expected | Controller/light-gun enumeration is limited | Chuck/Gunner must not report live connected state from saved config alone |
| LaunchBox plugin missing/offline | Degraded only for plugin-only actions; not a core LoRa blocker if direct library/fallback launch routes are healthy | Native LaunchBox bridge actions are unavailable | LoRa must identify the fallback path used; plugin-only features stay unavailable |
| Hotkey reconnect loop | Degraded while reconnecting; failure if hotkey actions never reconnect during live play | Overlay/global hotkey channel is interrupted | Log reconnect attempts with final connected/failed state |
| `/api/ai/health` 404 | Expected degraded compatibility signal when gateway-side provider is configured | Backend may not expose the legacy AI health route | Gateway must report actual provider readiness and avoid treating this legacy 404 as a fatal startup error |

## Release Note

As of this implementation batch, the release candidate remains blocked from a
10/10 appliance claim until live physical proof resolves or waives the hardware
dependent rows above: LED output, USB encoder proof, Retro Shooter detection,
voice STT/TTS, and Fleet Manager heartbeat/command lifecycle.
