/**
 * deweyImages.js — Serves local artwork from the Dewey art library
 * 
 * GET /api/dewey/image?path=Arcade/Arcade - Cabinet/Ms. Pac-Man-01.png
 * 
 * Security: validates path is relative and within the art root.
 * Caching: 24h for static artwork files.
 */

import { Router } from 'express';
import path from 'path';
import fs from 'fs';

const router = Router();

// Art root — configurable via env, defaults to W: drive master build
const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT
  || 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';

// MIME types for image files
const MIME_TYPES = {
  '.png':  'image/png',
  '.jpg':  'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif':  'image/gif',
  '.bmp':  'image/bmp',
  '.webp': 'image/webp',
};

/**
 * GET / — Serve an image from the Dewey art library
 * Query params:
 *   path (required): Relative path within the art root
 */
router.get('/', (req, res) => {
  const relativePath = req.query.path;

  if (!relativePath || typeof relativePath !== 'string') {
    return res.status(400).json({ error: 'path query parameter required' });
  }

  // Security: block path traversal
  if (relativePath.includes('..') || path.isAbsolute(relativePath)) {
    return res.status(403).json({ error: 'Invalid path' });
  }

  const fullPath = path.join(DEWEY_ART_ROOT, relativePath);

  // Verify the resolved path is still under the art root
  const resolved = path.resolve(fullPath);
  const rootResolved = path.resolve(DEWEY_ART_ROOT);
  if (!resolved.startsWith(rootResolved)) {
    return res.status(403).json({ error: 'Access denied: path outside art library' });
  }

  // Check file exists
  if (!fs.existsSync(fullPath)) {
    return res.status(404).json({ error: 'Image not found' });
  }

  // Determine content type
  const ext = path.extname(fullPath).toLowerCase();
  const contentType = MIME_TYPES[ext] || 'application/octet-stream';

  // Serve with cache headers (artwork is static)
  res.set({
    'Content-Type': contentType,
    'Cache-Control': 'public, max-age=86400', // 24 hours
    'X-Dewey-Art': 'local',
  });

  const stream = fs.createReadStream(fullPath);
  stream.on('error', (err) => {
    console.error('[Dewey Images] Read error:', err.message);
    if (!res.headersSent) {
      res.status(500).json({ error: 'Failed to read image' });
    }
  });
  stream.pipe(res);
});

export default router;
