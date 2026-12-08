import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';

// Built at runtime, so this file never holds the number itself.
const NUMBER = ['6724', '9290'].join('');
const ROOT = new URL('..', import.meta.url).pathname;
const SKIPPED = new Set([
  'node_modules',
  'dist',
  'test-results',
  'playwright-report',
]);
const CHECKED = /\.(vue|ts|tsx|json|mjs|js)$/;

function* files(folder) {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (!SKIPPED.has(entry.name) && !entry.name.startsWith('.')) {
        yield* files(join(folder, entry.name));
      }
    } else if (CHECKED.test(entry.name)) {
      yield join(folder, entry.name);
    }
  }
}

test('no frontend file holds the Lipa Namba number', () => {
  // covers: spec 0034 AC-5 (the number lives only in frappe_books/subscription/lipa_namba.py)
  const holding = [...files(ROOT)].filter((file) =>
    readFileSync(file, 'utf8').includes(NUMBER)
  );
  assert.deepEqual(holding, []);
});
