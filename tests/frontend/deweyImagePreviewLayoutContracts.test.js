import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');

const deweyPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'DeweyPanel.jsx'),
  'utf8',
);

const deweyPanelCss = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'DeweyPanel.css'),
  'utf8',
);

function readCssBlock(source, selector, startAt = 0) {
  const selectorIndex = source.indexOf(selector, startAt);
  expect(selectorIndex).toBeGreaterThanOrEqual(0);

  const openBraceIndex = source.indexOf('{', selectorIndex);
  expect(openBraceIndex).toBeGreaterThan(selectorIndex);

  const closeBraceIndex = source.indexOf('}', openBraceIndex);
  expect(closeBraceIndex).toBeGreaterThan(openBraceIndex);

  return source.slice(openBraceIndex + 1, closeBraceIndex);
}

describe('Dewey image preview layout contracts', () => {
  it('sizes the lightbox to each asset with contain-fit media', () => {
    const panelBlock = readCssBlock(
      deweyPanelCss,
      '.dewey-historian .dh-image-preview-panel',
    );
    const stageBlock = readCssBlock(
      deweyPanelCss,
      '.dewey-historian .dh-image-preview-stage',
    );
    const mediaBlock = readCssBlock(
      deweyPanelCss,
      '.dewey-historian .dh-image-preview-media img,',
    );

    expect(panelBlock).toContain('height: auto;');
    expect(panelBlock).toContain('max-height: 92vh;');
    expect(panelBlock).toContain('WHY(DEWEY-GALLERY-01)');
    expect(stageBlock).toContain('flex: 0 1 auto;');
    expect(mediaBlock).toContain('width: auto;');
    expect(mediaBlock).toContain('height: auto;');
    expect(mediaBlock).toContain('object-fit: contain;');
    expect(mediaBlock).not.toContain('width: 100%;');
    expect(mediaBlock).not.toContain('height: 100%;');
  });

  it('keeps mobile preview media inside the viewport cap', () => {
    const mobileStart = deweyPanelCss.lastIndexOf('@media (max-width: 640px)');
    expect(mobileStart).toBeGreaterThanOrEqual(0);

    const panelBlock = readCssBlock(
      deweyPanelCss,
      '.dewey-historian .dh-image-preview-panel',
      mobileStart,
    );
    const mediaBlock = readCssBlock(
      deweyPanelCss,
      '.dewey-historian .dh-image-preview-media img,',
      mobileStart,
    );

    expect(panelBlock).toContain('max-height: 94vh;');
    expect(mediaBlock).toContain('max-height: calc(94vh - 120px);');
  });

  it('keeps arrow buttons as viewer-step controls inside the stopped-propagation panel', () => {
    expect(deweyPanelSource).toContain(
      '<div className="dh-image-preview-panel" onClick={(event) => event.stopPropagation()}>',
    );
    expect(deweyPanelSource).toContain('onClick={(event) => stepImageViewer(-1, event)}');
    expect(deweyPanelSource).toContain('onClick={(event) => stepImageViewer(1, event)}');
    expect(deweyPanelSource).toContain('dh-image-preview-nav-glyph');
    expect(deweyPanelSource).toContain('dh-image-preview-media');
    expect(deweyPanelSource).toContain('stop the backdrop close handler so the first nav tap always advances the gallery');
    expect(deweyPanelSource).toContain('const stepImageViewer = useCallback((direction, event) => {');
    expect(deweyPanelSource).toContain('return { ...prev, index: nextIndex }');
  });
});