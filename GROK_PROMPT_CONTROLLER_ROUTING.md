# GROK WORK ORDER: Dewey Resolver — Controller + Accessory Routing

**Priority:** HIGH
**Context:** Arcade Assistant → Dewey Knowledge Base → Console Hardware Expansion
**Scope:** 2 files, ~4 changes total
**Why:** We just populated 50+ controller/accessory photos across 30 consoles. The resolver can serve console photos but has NO routing logic for controller or accessory queries. A kid asking "show me the N64 controller" gets nothing.

---

## Background (READ THIS FIRST)

The Dewey resolver at `gateway/routes/deweySearch.js` already handles console hardware queries:
- `isConsoleHardwareQuery()` detects "what does a Dreamcast look like?" 
- `resolveLocalImage()` looks up `console_photo` in the index
- `IMAGE_TYPE_PRIORITIES.console_hardware` falls back: `console_photo → controller_photo → console_packaging → box_front`

**The gap:** There is NO separate detection for controller-specific or accessory-specific queries. When a kid says "show me the N64 controller", `isConsoleHardwareQuery()` triggers (because "controller" matches `hasHardwareWord`), but `resolveLocalImage()` ONLY looks for `console_photo`. It never checks `controller_photo` or `accessories`.

**The art index now has these entries** (verified after rebuild):
- `controller_photo` entries for 24 consoles
- `accessories` entries for 14 consoles
- `console_photo` entries for all 30 consoles

---

## CHANGE 1: Add intent sub-detection in resolveLocalImage()

**File:** `gateway/routes/deweySearch.js`
**Location:** Inside the `isConsoleHardwareQuery(queryHint)` block of `resolveLocalImage()` (around line 540)

**WHY:** The hardware path currently only checks `console_photo`. We need to detect WHAT TYPE of hardware the kid is asking about and look for the right image type first.

**Find this existing code:**
```javascript
    if (platformFolder && artIndex?.games) {
      const platKey = platformFolder.toLowerCase();
      // The index stores console hardware entries under composite keys.
      // WHY: extractTitle('Sega Dreamcast Console-01.png') produces 'Sega Dreamcast Console',
      // so the index key becomes 'sega dreamcast console|sega dreamcast'.
      // We try multiple key shapes for robustness: with/without 'console' suffix,
      // composite and plain. This ensures the lookup succeeds regardless of filename convention.
      const candidates = [
        `${platKey} console|${platKey}`,  // "sega dreamcast console|sega dreamcast" (most common)
        `${platKey} console`,              // plain key with console suffix
        `${platKey}|${platKey}`,           // "sega dreamcast|sega dreamcast" (if files renamed)
        platKey                            // plain platform key (backward compat)
      ];
      let hwEntry = null;
      for (const k of candidates) {
        const candidate = artIndex.games[k];
        if (candidate?.images?.console_photo?.length > 0) {
          hwEntry = candidate;
          break;
        }
      }
      if (hwEntry?.images?.console_photo?.length > 0) {
        const first = hwEntry.images.console_photo[0];
        const relativePath = (typeof first === 'string') ? first : first.path;
        console.log(`[Dewey Search] 🎯 LOCAL console hardware photo for "${platformFolder}": ${relativePath}`);
        return {
          url: `/api/dewey/image?path=${encodeURIComponent(relativePath)}`,
          metadata: null,
          isConsoleHardware: true,
          isLocalArtwork: true,
          platform: platformFolder
        };
      }
```

**Replace with:**
```javascript
    if (platformFolder && artIndex?.games) {
      const platKey = platformFolder.toLowerCase();
      const q = (queryHint || '').toLowerCase();

      // WHY (Controller/Accessory routing): Detect what sub-type of hardware the
      // kid is asking about. "show me the N64 controller" should serve controller_photo,
      // not console_photo. "show me the Dreamcast VMU" should serve accessories.
      // Default to console_photo if no specific sub-type word is found.
      const isControllerQuery = /\b(controller|gamepad|joypad|joystick|remote|wiimote|dualshock|d-pad|dpad)\b/.test(q);
      const isAccessoryQuery = /\b(accessor|memory card|rumble pak|zapper|light gun|vmu|transfer pak|multitap|eyetoy|balance board|classic controller|super scope|power pad|gba player|dvd remote|mouse|paddle)\b/.test(q);

      // Determine which image types to try, in priority order
      let imageTypePriority;
      if (isControllerQuery) {
        // WHY: Controller-first, then console photo as fallback (some consoles
        // don't have separate controller photos — handhelds like Game Boy, PSP)
        imageTypePriority = ['controller_photo', 'console_photo', 'accessories'];
      } else if (isAccessoryQuery) {
        // WHY: Accessory-first, then controller (some accessories like paddles
        // could be filed under either), then console as last resort
        imageTypePriority = ['accessories', 'controller_photo', 'console_photo'];
      } else {
        // Default: console photo first (the physical console itself)
        imageTypePriority = ['console_photo', 'controller_photo', 'console_packaging'];
      }

      // Build candidate index keys — filenames create keys like "sega dreamcast console|sega dreamcast"
      // or "sega dreamcast controller|sega dreamcast" depending on the file's extractTitle result
      const keySuffixes = ['console', 'controller', 'vmu', 'zapper', 'rob', 'rumble pak',
                           'controller pak', 'transfer pak', 'memory card', 'multitap',
                           'eyetoy', 'dvd remote', 'mouse', 'paddle', '3d pad',
                           'balance board', 'classic controller', 'gba player',
                           'power pad', 'super scope'];
      const candidates = [];
      for (const suffix of keySuffixes) {
        candidates.push(`${platKey} ${suffix}|${platKey}`);
        candidates.push(`${platKey} ${suffix}`);
      }
      candidates.push(`${platKey}|${platKey}`);
      candidates.push(platKey);

      // Search all candidate entries for the best matching image type
      for (const imgType of imageTypePriority) {
        for (const k of candidates) {
          const entry = artIndex.games[k];
          if (entry?.images?.[imgType]?.length > 0) {
            const first = entry.images[imgType][0];
            const relativePath = (typeof first === 'string') ? first : first.path;
            console.log(`[Dewey Search] 🎯 LOCAL ${imgType} for "${platformFolder}": ${relativePath}`);
            return {
              url: `/api/dewey/image?path=${encodeURIComponent(relativePath)}`,
              metadata: null,
              isConsoleHardware: true,
              isLocalArtwork: true,
              platform: platformFolder,
              resolvedImageTypeKey: imgType
            };
          }
        }
      }
```

---

## CHANGE 2: Update isConsoleHardwareQuery to also catch controller/accessory queries

**File:** `gateway/routes/deweySearch.js`
**Location:** `isConsoleHardwareQuery()` function (around line 316)

**WHY:** The `hasHardwareWord` regex needs "controller", "gamepad", "joystick", "accessory", "memory card", "zapper", "vmu" etc. so that "show me the NES Zapper" or "Dreamcast VMU" also routes through the hardware path.

**Find this line:**
```javascript
  const hasHardwareWord = /\b(console|the console|hardware|the hardware|system|the system|the machine|the unit)\b/.test(q);
```

**Replace with:**
```javascript
  // WHY: Expanded to include controller/accessory words so "show me the N64 controller"
  // and "show me the Dreamcast VMU" both enter the hardware path instead of being
  // treated as game queries. Without this, only "console" and "hardware" triggered it.
  const hasHardwareWord = /\b(console|the console|hardware|the hardware|system|the system|the machine|the unit|controller|gamepad|joypad|joystick|remote|wiimote|dualshock|accessor|memory card|rumble pak|zapper|light gun|vmu|transfer pak|multitap|eyetoy|balance board|super scope|power pad|paddle)\b/.test(q);
```

---

## CHANGE 3: Add controller/accessory phrases to PHRASE_TO_MEDIA_TYPE

**File:** `gateway/routes/deweySearch.js`
**Location:** Inside `PHRASE_TO_MEDIA_TYPE` object (around line 179-198)

**WHY:** When `detectImageIntent()` runs for non-hardware paths, these phrases should also map correctly. Belt-and-suspenders with Change 2.

**Find this block (at the end of the console hardware phrases):**
```javascript
  'console packaging': 'Console Packaging',
};
```

**Add BEFORE the closing `};`:**
```javascript
  'console packaging': 'Console Packaging',
  // Controller + accessory phrases — Dewey KB Expansion Phase 2.
  // WHY: Maps natural language requests for specific hardware peripherals
  // to the correct media type folders so detectImageIntent can route them.
  'rumble pak': 'Accessories',
  'rumble pack': 'Accessories',
  'transfer pak': 'Accessories',
  'controller pak': 'Accessories',
  'zapper': 'Accessories',
  'light gun': 'Accessories',
  'vmu': 'Accessories',
  'visual memory': 'Accessories',
  'super scope': 'Accessories',
  'power pad': 'Accessories',
  'balance board': 'Accessories',
  'eyetoy': 'Accessories',
  'eye toy': 'Accessories',
  'dvd remote': 'Accessories',
  'multitap': 'Accessories',
  'multi tap': 'Accessories',
  'gba player': 'Accessories',
};
```

---

## CHANGE 4: Commit

```bash
git add gateway/routes/deweySearch.js
git commit -m "feat(dewey): route controller + accessory queries to correct image types

WHY: 50+ controller/accessory photos were added to the Dewey art archive but
the resolver only checked console_photo. Kids asking 'show me the N64 controller'
or 'what does the Dreamcast VMU look like' got no result. Now the resolver detects
sub-type (controller vs accessory vs console) and searches the matching image type
first, with intelligent fallbacks."
```

**DO NOT push.** Just commit locally.

---

## Verification

After making changes, run this to verify the resolver can find controllers:

```bash
node -e "
const idx = require('./gateway/data/dewey_art_index.json');
const tests = ['n64 controller', 'dreamcast controller', 'nes zapper', 'atari 2600 joystick'];
for (const t of tests) { 
  const keys = Object.keys(idx.games).filter(k => k.includes(t.split(' ')[0]));
  const found = keys.find(k => idx.games[k]?.images?.controller_photo || idx.games[k]?.images?.accessories);
  console.log(found ? '✅' : '❌', t, found || 'NOT FOUND');
}
"
```
