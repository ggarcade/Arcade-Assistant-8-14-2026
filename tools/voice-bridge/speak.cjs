/**
 * Antigravity Voice Bridge
 * 
 * Converts agent text responses to speech via ElevenLabs.
 * Only active when "voice mode" is enabled (filming/recording).
 * 
 * Usage:
 *   node speak.js "Text to speak"              -- speaks if voice mode is ON
 *   node speak.js --force "Text to speak"       -- speaks regardless of mode
 *   node speak.js --on                          -- enable voice mode
 *   node speak.js --off                         -- disable voice mode
 *   node speak.js --status                      -- check current mode
 * 
 * Voice: Brian (deep, resonant, comforting)
 * Voice ID: nPczCjzI2devNBz1zQrb
 */

const fs = require('fs');
const path = require('path');
const https = require('https');
const { exec } = require('child_process');

// --- Config ---
const BRIDGE_DIR = __dirname;
const FLAG_FILE = path.join(BRIDGE_DIR, '.voice-active');
const ENV_FILE = path.join(BRIDGE_DIR, '.env');
const AUDIO_DIR = path.join(BRIDGE_DIR, 'audio');

// Load .env
function loadEnv() {
  const envPath = ENV_FILE;
  if (!fs.existsSync(envPath)) {
    console.error('[Voice Bridge] ERROR: .env file not found at', envPath);
    process.exit(1);
  }
  const lines = fs.readFileSync(envPath, 'utf-8').split('\n');
  const env = {};
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eqIdx = trimmed.indexOf('=');
    if (eqIdx > 0) {
      env[trimmed.substring(0, eqIdx).trim()] = trimmed.substring(eqIdx + 1).trim();
    }
  }
  return env;
}

// --- Mode Toggle ---
function enableVoiceMode() {
  fs.writeFileSync(FLAG_FILE, new Date().toISOString() + '\n', 'utf-8');
  console.log('[Voice Bridge] VOICE MODE: ON -- Brian is live. Credits will be used.');
  console.log('[Voice Bridge] Run "node speak.js --off" or press Stream Deck to disable.');
}

function disableVoiceMode() {
  if (fs.existsSync(FLAG_FILE)) fs.unlinkSync(FLAG_FILE);
  console.log('[Voice Bridge] VOICE MODE: OFF -- Text only. No credits used.');
}

function isVoiceModeActive() {
  return fs.existsSync(FLAG_FILE);
}

function showStatus() {
  const active = isVoiceModeActive();
  console.log(`[Voice Bridge] Voice Mode: ${active ? 'ON (Brian is live)' : 'OFF (text only)'}`);
  if (active) {
    const activated = fs.readFileSync(FLAG_FILE, 'utf-8').trim();
    console.log(`[Voice Bridge] Activated at: ${activated}`);
  }
}

// --- TTS ---
function speak(text, force = false) {
  if (!force && !isVoiceModeActive()) {
    // Silent exit - no credits burned
    return;
  }

  const env = loadEnv();
  const apiKey = env.ELEVENLABS_API_KEY;
  const voiceId = env.VOICE_ID || 'nPczCjzI2devNBz1zQrb';
  const modelId = env.MODEL_ID || 'eleven_monolingual_v1';
  const stability = parseFloat(env.STABILITY || '0.5');
  const similarityBoost = parseFloat(env.SIMILARITY_BOOST || '0.75');

  if (!apiKey || apiKey === 'placeholder-boot-only') {
    console.error('[Voice Bridge] ERROR: No valid API key in .env');
    process.exit(1);
  }

  // Truncate to ElevenLabs limit
  const safeText = text.substring(0, 5000);

  const requestBody = JSON.stringify({
    text: safeText,
    model_id: modelId,
    voice_settings: {
      stability: stability,
      similarity_boost: similarityBoost
    }
  });

  // Ensure audio dir exists
  if (!fs.existsSync(AUDIO_DIR)) fs.mkdirSync(AUDIO_DIR, { recursive: true });

  const audioFile = path.join(AUDIO_DIR, `response-${Date.now()}.mp3`);

  const options = {
    hostname: 'api.elevenlabs.io',
    path: `/v1/text-to-speech/${voiceId}`,
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'xi-api-key': apiKey,
      'Content-Length': Buffer.byteLength(requestBody)
    }
  };

  console.log(`[Voice Bridge] Generating speech (${safeText.length} chars)...`);

  const req = https.request(options, (res) => {
    if (res.statusCode !== 200) {
      let errorData = '';
      res.on('data', chunk => errorData += chunk);
      res.on('end', () => {
        console.error(`[Voice Bridge] ElevenLabs API error ${res.statusCode}: ${errorData}`);
      });
      return;
    }

    const chunks = [];
    res.on('data', chunk => chunks.push(chunk));
    res.on('end', () => {
      const audioBuffer = Buffer.concat(chunks);
      fs.writeFileSync(audioFile, audioBuffer);
      console.log(`[Voice Bridge] Audio saved: ${audioFile} (${audioBuffer.length} bytes)`);

      // Play audio using PowerShell MediaPlayer
      playAudio(audioFile);
    });
  });

  req.on('error', (err) => {
    console.error('[Voice Bridge] Request error:', err.message);
  });

  req.write(requestBody);
  req.end();
}

function playAudio(filePath) {
  // Use PowerShell's MediaPlayer for MP3 playback
  const psScript = `
    Add-Type -AssemblyName PresentationCore
    $player = New-Object System.Windows.Media.MediaPlayer
    $player.Open([uri]"file:///${filePath.replace(/\\/g, '/')}")
    $player.Play()
    Start-Sleep -Milliseconds 500
    while ($player.Position -lt $player.NaturalDuration.TimeSpan) {
      Start-Sleep -Milliseconds 100
    }
    $player.Close()
  `;

  const child = exec(`powershell -ExecutionPolicy Bypass -Command "${psScript.replace(/"/g, '\\"').replace(/\n/g, '; ')}"`, (err) => {
    if (err) {
      console.error('[Voice Bridge] Playback error:', err.message);
      console.log('[Voice Bridge] You can manually play:', filePath);
    } else {
      console.log('[Voice Bridge] Playback complete.');
    }
  });
}

// --- CLI ---
const args = process.argv.slice(2);

if (args.length === 0) {
  console.log('Antigravity Voice Bridge');
  console.log('=======================');
  console.log('Usage:');
  console.log('  node speak.js --on              Enable voice mode (filming)');
  console.log('  node speak.js --off             Disable voice mode (saves credits)');
  console.log('  node speak.js --status          Check current mode');
  console.log('  node speak.js "Hello world"     Speak text (if voice mode is ON)');
  console.log('  node speak.js --force "Hello"   Speak text (regardless of mode)');
  showStatus();
  process.exit(0);
}

if (args[0] === '--on') {
  enableVoiceMode();
} else if (args[0] === '--off') {
  disableVoiceMode();
} else if (args[0] === '--status') {
  showStatus();
} else if (args[0] === '--force') {
  const text = args.slice(1).join(' ');
  if (!text) {
    console.error('[Voice Bridge] No text provided.');
    process.exit(1);
  }
  speak(text, true);
} else {
  const text = args.join(' ');
  speak(text);
}
