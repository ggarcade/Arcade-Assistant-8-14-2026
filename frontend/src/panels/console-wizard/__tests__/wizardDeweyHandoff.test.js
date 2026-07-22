import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../ConsoleWizardPanel.jsx', import.meta.url), 'utf8');

test('Wizard always fetches the canonical Dewey handoff target', () => {
  assert.match(source, /fetchJSON\('\/api\/local\/dewey\/handoff\/console_wizard'\)/);
  assert.match(source, /persistedHandoff = result\?\.handoff \|\| null/);
});

test('Wizard surfaces the exact summary and structured context as a distinct message', () => {
  assert.match(source, /'DEWEY HANDOFF'/);
  assert.match(source, /`Summary: \$\{summary\}`/);
  assert.match(source, /`Context: \$\{JSON\.stringify\(context\)\}`/);
  assert.match(source, /topic: record\.topic/);
  assert.match(source, /active_subject: record\.active_subject/);
});

test('handoff is resolved before the shared conversation restore can mount', () => {
  assert.match(source, /const \[handoffReady, setHandoffReady\] = useState\(false\)/);
  assert.match(source, /setChatInitialMessages\(\[\{/);
  assert.match(source, /setHandoffReady\(true\)/);
  assert.match(source, /\{handoffReady && \(/);
  assert.match(source, /handoffProcessedRef\.current !== fingerprint/);
});
