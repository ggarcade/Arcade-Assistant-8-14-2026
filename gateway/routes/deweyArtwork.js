/**
 * deweyArtwork.js — Serves Dewey archive artwork referenced by the media resolver.
 *
 * GET /api/dewey/artwork/<encoded relative path>
 *
 * The resolver emits two URL shapes (launchboxIndex.js buildImageUrl):
 *   A) /api/dewey/artwork/Dewey%20Images%20Artwork%20.../Arcade/Arcade%20-%20Cabinet/Tron-01.png
 *      (index relative_path values include the artwork folder name itself)
 *   B) /api/dewey/artwork/Arcade/Arcade%20-%20Cabinet/Tron-01.png
 * Both must resolve to the same file, so a leading artwork-folder segment is
 * stripped before resolution.
 *
 * The artwork root is resolved per request from AA_DRIVE_ROOT so a cloned
 * drive serves from its own root without a rebuilt config.
 * Security: rejects traversal, absolute paths, and anything resolving outside
 * the artwork root — same contract as deweyImages.js.
 */

import { Router } from 'express';
import path from 'path';
import fs from 'fs';

const router = Router();

export const DEWEY_ARTWORK_FOLDER = 'Dewey Images Artwork for Arcade Assistant General Questions';

const MIME_TYPES = {
  '.png':  'image/png',
  '.jpg':  'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif':  'image/gif',
  '.bmp':  'image/bmp',
  '.webp': 'image/webp',
};

function resolveArtworkRoot() {
  const driveRoot = (process.env.AA_DRIVE_ROOT || '').trim();
  if (!driveRoot) return null;
  return path.join(driveRoot, DEWEY_ARTWORK_FOLDER);
}

router.get(/.*/, (req, res) => {
  const artworkRoot = resolveArtworkRoot();
  if (!artworkRoot || !fs.existsSync(artworkRoot)) {
    return res.status(503).json({ error: 'Dewey artwork library unavailable on this drive' });
  }

  let decoded;
  try {
    decoded = decodeURIComponent(req.path);
  } catch {
    return res.status(400).json({ error: 'Malformed artwork path' });
  }

  const segments = decoded.split('/').filter(Boolean);
  if (segments.length && segments[0].toLowerCase() === DEWEY_ARTWORK_FOLDER.toLowerCase()) {
    segments.shift();
  }
  if (!segments.length) {
    return res.status(400).json({ error: 'Artwork path required' });
  }
  const relativePath = segments.join('/');
  if (relativePath.includes('..') || relativePath.includes(':') || path.isAbsolute(relativePath)) {
    return res.status(403).json({ error: 'Invalid artwork path' });
  }

  const resolved = path.resolve(artworkRoot, relativePath);
  const rootResolved = path.resolve(artworkRoot);
  if (resolved !== rootResolved && !resolved.startsWith(rootResolved + path.sep)) {
    return res.status(403).json({ error: 'Access denied: path outside artwork library' });
  }

  if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) {
    return res.status(404).json({ error: 'Artwork not found' });
  }

  const ext = path.extname(resolved).toLowerCase();
  res.set({
    'Content-Type': MIME_TYPES[ext] || 'application/octet-stream',
    'Cache-Control': 'public, max-age=86400',
    'X-Dewey-Art': 'local',
  });

  const stream = fs.createReadStream(resolved);
  stream.on('error', (err) => {
    console.error('[Dewey Artwork] Read error:', err.message);
    if (!res.headersSent) {
      res.status(500).json({ error: 'Failed to read artwork' });
    }
  });
  stream.pipe(res);
});

export default router;
