import fs from 'fs';
import path from 'path';
import { getDriveRoot, getProjectRoot } from '../utils/driveDetection.js';

let aliasCache = null;

function normalizeAliasKey(value = '') {
  return String(value || '')
    .toLowerCase()
    .replace(/['']/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function readAliasFile(filePath) {
  try {
    if (!filePath || !fs.existsSync(filePath)) return {};
    const data = JSON.parse(fs.readFileSync(filePath, 'utf8'));
    return data && typeof data.aliases === 'object' && data.aliases
      ? data.aliases
      : {};
  } catch (error) {
    console.warn('[TitleAliases] Failed to load title aliases:', error.message);
    return {};
  }
}

export function loadTitleAliases() {
  if (aliasCache) return aliasCache;

  const projectRoot = getProjectRoot();
  const projectAliasesPath = path.join(projectRoot, 'configs', 'title_aliases.json');
  const driveRoot = getDriveRoot();
  const driveAliasesPath = driveRoot ? path.join(driveRoot, 'configs', 'title_aliases.json') : null;

  const aliases = {
    ...readAliasFile(projectAliasesPath)
  };

  if (driveAliasesPath && path.resolve(driveAliasesPath) !== path.resolve(projectAliasesPath)) {
    Object.assign(aliases, readAliasFile(driveAliasesPath));
  }

  aliasCache = aliases;
  return aliasCache;
}

export function applyTitleAlias(title, { allowEmbedded = false } = {}) {
  const text = String(title || '').trim();
  if (!text) return title;

  const normalizedText = normalizeAliasKey(text);
  if (!normalizedText) return title;

  const entries = Object.entries(loadTitleAliases())
    .map(([alias, canonical]) => ({
      alias,
      aliasKey: normalizeAliasKey(alias),
      canonical
    }))
    .filter(entry => entry.aliasKey && entry.canonical)
    .sort((left, right) => right.aliasKey.length - left.aliasKey.length);

  for (const entry of entries) {
    if (normalizedText === entry.aliasKey) {
      return entry.canonical;
    }
  }

  if (allowEmbedded) {
    for (const entry of entries) {
      if (entry.aliasKey.length < 9) continue;
      const pattern = new RegExp(`(?:^|\\s)${entry.aliasKey.replace(/ /g, '\\s+')}(?:\\s|$)`);
      if (pattern.test(normalizedText)) {
        return entry.canonical;
      }
    }
  }

  return title;
}

export function __clearTitleAliasCacheForTests() {
  aliasCache = null;
}
