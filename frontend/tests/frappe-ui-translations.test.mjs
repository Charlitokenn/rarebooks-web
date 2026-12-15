import assert from 'node:assert/strict';
import { test, after } from 'node:test';
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

// spec 0033 AC-11: frappe-ui's fixed English goes through a global `__`, set
// from the same boot messages `t` reads, by a patch-package patch.
const frontend = fileURLToPath(new URL('..', import.meta.url));
const patches = path.join(frontend, 'patches');

const directory = await mkdtemp(path.join(tmpdir(), 'books-translate-tests-'));
after(() => rm(directory, { recursive: true, force: true }));
const output = path.join(directory, 'translations.cjs');
await build({
  absWorkingDir: frontend,
  entryPoints: ['src/web/translations.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  outfile: output,
});
const { createTranslate, useTranslations } = createRequire(import.meta.url)(
  output
);

test('the frappe-ui patch matches the installed frappe-ui version', async () => {
  const manifest = JSON.parse(
    await readFile(path.join(frontend, 'package.json'), 'utf8')
  );
  const installed = JSON.parse(
    await readFile(
      path.join(frontend, 'node_modules/frappe-ui/package.json'),
      'utf8'
    )
  );
  const names = (await readdir(patches)).filter((name) =>
    name.startsWith('frappe-ui+')
  );

  // A frappe-ui upgrade must come with a patch rebuilt for it.
  assert.equal(manifest.dependencies['frappe-ui'], installed.version);
  assert.deepEqual(names, [`frappe-ui+${installed.version}.patch`]);
  assert.equal(manifest.scripts.postinstall, 'patch-package --error-on-fail');
});

test('every file the patch touches is patched in node_modules', async () => {
  const patch = await readFile(
    path.join(patches, 'frappe-ui+1.0.0.patch'),
    'utf8'
  );
  const files = [...patch.matchAll(/^\+\+\+ b\/(.+)$/gm)].map(([, file]) =>
    file.trim()
  );
  assert.ok(files.length > 20, 'the patch lists the frappe-ui files');

  for (const file of files) {
    const source = await readFile(path.join(frontend, file), 'utf8');
    if (file.endsWith('utils/translate.ts')) {
      assert.match(source, /export function __\(/, file);
      continue;
    }
    // The date picker's names come from the global dayjs locale, not __ (AC-18).
    if (file.endsWith('DatePicker/utils.ts')) {
      assert.match(source, /export function monthLabels\(/, file);
      assert.match(source, /export function weekdayLabels\(/, file);
      continue;
    }
    if (file.endsWith('DatePicker/composables.ts')) {
      assert.match(source, /format\.replace\(\/DD\/g, 'D'\)/, file);
      continue;
    }
    assert.match(
      source,
      /import \{ __ \} from '[./]+(utils\/)?translate'/,
      file
    );
    assert.match(source, /__\('/, file);
  }
});

test('the patch wraps the fixed strings named in AC-11', async () => {
  const read = (file) =>
    readFile(path.join(frontend, 'node_modules/frappe-ui/src', file), 'utf8');

  assert.match(
    await read('components/DatePicker/DatePicker.vue'),
    /__\('Today'\)/
  );
  assert.match(
    await read('components/DatePicker/DatePicker.vue'),
    /__\('Shortcuts'\)/
  );
  assert.match(
    await read('components/DatePicker/DateTimePicker.vue'),
    /__\('Now'\)/
  );
  assert.match(await read('components/Dialog/Dialog.vue'), /__\('Close'\)/);
  assert.match(
    await read('components/Select/Select.vue'),
    /__\('Select option'\)/
  );
  assert.match(
    await read('components/Combobox/Combobox.vue'),
    /__\('Select option'\)/
  );
});

test('the calendar reads month and weekday names at render time (AC-18)', async () => {
  const panel = await readFile(
    path.join(
      frontend,
      'node_modules/frappe-ui/src/components/DatePicker/CalendarPanel.vue'
    ),
    'utf8'
  );

  // A module level list would keep English captured before the boot step.
  assert.doesNotMatch(panel, /const WEEKDAYS = \[/);
  assert.doesNotMatch(panel, /import \{ months \} from/);
  assert.match(panel, /computed\(\(\) => monthLabels\(\)\)/);
  assert.match(panel, /computed\(\(\) => weekdayLabels\(\)\)/);
  assert.match(panel, /in weekdayNames"/);
  assert.match(panel, /in monthNames"/);
});

test('__ translates with Frappe rules: context, placeholders, English fallback', () => {
  const translate = createTranslate({
    Today: 'Leo',
    'Close:Dialog': 'Funga dirisha',
    Close: 'Funga',
    'Page {0} of {1}': 'Ukurasa {0} kati ya {1}',
    Blank: '  ',
  });

  assert.equal(translate('Today'), 'Leo');
  assert.equal(translate('Close'), 'Funga');
  assert.equal(translate('Close', [], 'Dialog'), 'Funga dirisha');
  assert.equal(translate('Today', [], 'Calendar'), 'Leo');
  assert.equal(translate('Page {0} of {1}', [2, 9]), 'Ukurasa 2 kati ya 9');
  assert.equal(translate('Not translated'), 'Not translated');
  assert.equal(translate('Blank'), 'Blank');
});

test('useTranslations sets window.__ from the boot messages', () => {
  globalThis.window = {};
  try {
    useTranslations({ Today: 'Leo' });
    assert.equal(globalThis.window.__('Today'), 'Leo');
    assert.equal(globalThis.window.__('Now'), 'Now');
  } finally {
    delete globalThis.window;
  }
});
