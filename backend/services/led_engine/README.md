# led_engine — LED-Wiz hardware drivers

This package owns the runtime LED-Wiz hardware layer. Discovery enumerates
LED-Wiz USB descriptors and registers a driver per device.

## Driver selection

The canonical driver is **`LEDWizShimDriver`** (`ledwiz_shim_driver.py`). It
talks to the C++ shim daemon over `ledwiz_shim_client`. The daemon owns the
HID handle so multiple Python processes can share a single LED-Wiz without
fighting over the device. This is what `ledwiz_discovery.register_devices()`
actually puts in the registry.

The fallback driver is **`LEDWizDriver`** (`ledwiz_driver.py`). It is a pure
Python HID driver that opens the device directly with `hid.enumerate`. It is
kept for two reasons:

- Discovery probe — `ledwiz_discovery.discover_devices()` uses
  `LEDWizDriver.SUPPORTED_IDS` to filter USB descriptors before handing them
  to the shim driver. The discovery code does not actually run the fallback
  driver to control LEDs; it only borrows the vendor/product id table.
- Diagnostic standalone — operators can import `LEDWizDriver` from a debug
  REPL to confirm raw HID access works without bringing up the shim daemon.

`ledwiz_direct.py` is the Windows-ctypes daemon variant that some legacy
operator flows still launch via subprocess. It does not appear in the runtime
registry; the shim driver is preferred for everything new.

## Selection rules of thumb

- Production runtime — `LEDWizShimDriver` only.
- Discovery — `LEDWizDriver.SUPPORTED_IDS` filters the HID enumeration.
- Operator REPL or shim outage — `LEDWizDriver` can be used as a manual
  fallback; do not register it as the runtime driver.

## V2 notes

- `roll_call.py` is the V2 enumeration entry point. It still needs an API
  endpoint and real HID polling — see `TODO(blinky-v2)` in that module.
- The dead `ledwiz_dll_driver.py` and `ledwiz_dll_wrapper.py` files were
  deleted in the V1 cleanup pass; only the shim and HID drivers remain.
