# Unrestricted Thumbnail Generator — Setup Guide

## What We're Installing
**Fooocus** via **Stability Matrix** — a local image generator with:
- Zero content restrictions (runs on YOUR hardware, no cloud TOS)
- One-click install via Stability Matrix (handles AMD GPU setup automatically)
- SDXL quality (photorealistic or stylized)
- No accounts, no API keys, no subscriptions

## Hardware
- **GPU**: AMD Radeon RX 6750 XT (12GB VRAM)
- **Storage**: I:\LocalAI\ (4.3TB free)
- **Python**: 3.10.11 ✅
- **Git**: 2.50.0 ✅

## Step 1: Download Stability Matrix
1. Go to: https://github.com/LykosAI/StabilityMatrix/releases
2. Download the latest **StabilityMatrix-win-x64.zip**
3. Extract to `I:\LocalAI\StabilityMatrix\`

## Step 2: First Launch
1. Run `StabilityMatrix.exe`
2. It will ask where to store data — point it to `I:\LocalAI\StabilityMatrix\Data`
3. Skip any analytics/telemetry prompts

## Step 3: Install Fooocus
1. Go to "Packages" tab
2. Click "Add Package"
3. Select **Fooocus** from the list
4. When asked about GPU type, select **AMD / DirectML**
5. Click Install — it downloads everything (~6GB for the SDXL model)

## Step 4: Launch & Generate
1. Click "Launch" on Fooocus
2. Browser opens to `http://127.0.0.1:7865/`
3. Type your prompt: "arcade cabinet with Street Fighter artwork, neon lights, dark basement"
4. Hit Generate
5. Image saves locally — no cloud, no restrictions

## Performance Notes
- AMD via DirectML is slower than NVIDIA CUDA (~3-5x)
- Expect 30-90 seconds per image on the RX 6750 XT
- This is fine for thumbnail generation (not real-time)
- If performance is unacceptable, consider upgrading to an NVIDIA card later

## Integration with ThumbGen
Once Fooocus is working, the generated images can be used directly in the 
existing ThumbGen tool by saving them to the appropriate output folder.
