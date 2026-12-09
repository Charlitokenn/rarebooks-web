import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';

// Built at runtime, so this file never holds the numbers themselves.
const NUMBERS = [['6724', '9290'].join(''), ['2556', '3266', '8049'].join('')];
const REPO = new URL('../..', import.meta.url).pathname;
const CHECKED = /\.(vue|ts|tsx|json|mjs|js|py|csv|po|pot|html|css)$/;

/** Every tracked text file in `frontend/` and `frappe_books/`, the built /books bundle included. */
function trackedFiles() {
  const listed = execFileSync(
    'git',
    ['ls-files', '-z', '--', 'frontend', 'frappe_books'],
    { cwd: REPO, encoding: 'utf8' }
  );
  return listed
    .split('\0')
    .filter((file) => CHECKED.test(file))
    .map((file) => join(REPO, file));
}

test('no app file holds the Lipa Namba or WhatsApp number', () => {
  // covers: spec 0035 AC-5 (they live only in the control site's Books Lipa Namba Settings)
  const files = trackedFiles();
  assert.ok(files.length > 100, 'git ls-files listed the app files');
  const holding = files.filter((file) => {
    const text = readFileSync(file, 'utf8');
    return NUMBERS.some((number) => text.includes(number));
  });
  assert.deepEqual(holding, []);
});
