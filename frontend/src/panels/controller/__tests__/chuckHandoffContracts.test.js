import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const chuckSource = fs.readFileSync(path.join(here, '..', 'ControllerChuckPanel.jsx'), 'utf8');
const deweySource = fs.readFileSync(path.join(here, '..', '..', 'dewey', 'DeweyPanel.jsx'), 'utf8');

test('Chuck loads and visibly surfaces the persisted Dewey handoff before mounting chat', () => {
  assert.match(chuckSource, /fetch\('\/api\/local\/dewey\/handoff\/controller_chuck'/);
  assert.match(chuckSource, /'DEWEY HANDOFF'/);
  assert.match(chuckSource, /`Summary: \$\{summary\}`/);
  assert.match(chuckSource, /`Context: \$\{JSON\.stringify\(visibleContext\)\}`/);
  assert.match(chuckSource, /handoffReady \? \(/);
  assert.ok(
    chuckSource.indexOf('handoffReady ? (') < chuckSource.indexOf('<EngineeringBaySidebar'),
    'handoff readiness must gate sidebar mount so saved conversation restore cannot win the race',
  );
});

test('Dewey does not navigate when the handoff POST is not successful', () => {
  const sendStart = deweySource.indexOf('async function sendHandoffToServer');
  const handlerStart = deweySource.indexOf('const handleOpenPanel', sendStart);
  const handlerEnd = deweySource.indexOf('// Format timestamp', handlerStart);
  const sendSource = deweySource.slice(sendStart, handlerStart);
  const handlerSource = deweySource.slice(handlerStart, handlerEnd);

  assert.match(sendSource, /if \(!response\.ok\)/);
  assert.match(sendSource, /throw new Error/);
  assert.match(handlerSource, /catch \(error\)/);
  assert.match(handlerSource, /addMessage\(`/);
  assert.ok(
    handlerSource.indexOf('return\n    }') < handlerSource.indexOf('navigate(targetUrl)'),
    'the failed handoff branch must return before navigation',
  );
});
