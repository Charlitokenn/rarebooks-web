import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';
import {
  dialog,
  getAppMenuItems,
  language,
  stubFrappe,
  toast,
} from './helpers/frappe.mjs';

const SET_MY_LANGUAGE = '/api/method/frappe_books.language.set_my_language';
const BOOT = {
  current: 'en',
  draft_label: 'Rasimu',
  options: [
    { code: 'en', name: 'English', enabled: true, draft: false },
    { code: 'sw', name: 'Kiswahili', enabled: true, draft: true },
    { code: 'fr', name: 'Français', enabled: false, draft: false },
  ],
};

let reloads;
let toasts;
let posted = [];
let unregister;
// The module opens one channel per tab and keeps it, so the stub records that one instance.
const channels = [];
globalThis.BroadcastChannel = class {
  constructor() {
    channels.push(this);
  }
  postMessage(message) {
    posted.push(message);
  }
};

beforeEach(() => {
  window.frappe.boot.books.language = structuredClone(BOOT);
  reloads = 0;
  window.location.reload = () => (reloads += 1);
  toasts = [];
  toast.error = (message) => toasts.push(message);
  posted = [];
  language.savingLanguage.value = false;
  unregister = () => {};
});

afterEach(() => {
  unregister();
  delete window.frappe.boot.books.language;
});

const getLanguageMenu = () =>
  getAppMenuItems()
    .flatMap(({ options }) => options)
    .find(({ label }) => label === 'Language');

// covers: AC-1, AC-2, AC-3, AC-4
test('the app menu lists each language by its own name, the current one marked', () => {
  const items = getLanguageMenu().submenu;
  assert.deepEqual(
    items.map(({ label, selected, disabled }) => [label, selected, disabled]),
    [
      ['English', true, false],
      ['Kiswahili', false, false],
      // A disabled language stays listed while it is the user's, but can't be picked.
      ['Français', false, true],
    ]
  );
  // Only the draft language carries the badge, with the label the server translated.
  assert.equal(items[0].slots, undefined);
  assert.equal(items[1].slots.suffix().props.label, 'Rasimu');
});

// covers: AC-1 (phones open the same menu, without keyboard shortcuts)
test('the Language item is there with and without shortcuts', () => {
  assert.ok(getLanguageMenu());
  assert.ok(
    getAppMenuItems(() => {})
      .flatMap(({ options }) => options)
      .find(({ label }) => label === 'Language')
  );
});

// covers: AC-1, AC-6
test('picking a language saves it, reloads this tab and tells the others', async () => {
  const requests = stubFrappe(() => ({ message: null }));
  assert.equal(await language.switchLanguage('sw'), true);
  assert.deepEqual(
    requests.map(({ method, path, body }) => [method, path, body]),
    [['POST', SET_MY_LANGUAGE, { language: 'sw' }]]
  );
  assert.equal(reloads, 1);
  assert.deepEqual(posted, [{ language: 'sw' }]);
});

// covers: AC-1
test('picking the current language does nothing', async () => {
  const requests = stubFrappe(() => ({ message: null }));
  assert.equal(await language.switchLanguage('en'), false);
  assert.equal(requests.length, 0);
  assert.equal(reloads, 0);
});

// covers: AC-7
test('a refused save shows the server message, keeps the language and reloads nothing', async () => {
  stubFrappe(() => ({
    status: 417,
    body: {
      exc_type: 'ValidationError',
      _server_messages: JSON.stringify([
        JSON.stringify({ message: 'fr is not an enabled language.' }),
      ]),
    },
  }));
  assert.equal(await language.switchLanguage('fr'), false);
  assert.deepEqual(toasts, ['fr is not an enabled language.']);
  assert.equal(reloads, 0);
  assert.equal(language.savingLanguage.value, false);
});

// covers: AC-7
test('an offline save shows a connection message', async () => {
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  assert.equal(await language.switchLanguage('sw'), false);
  assert.deepEqual(toasts, [
    'Your language could not be changed. Check your connection and try again.',
  ]);
  assert.equal(reloads, 0);
});

// covers: AC-7
test('while a save runs the items are disabled and a second tap sends nothing', async () => {
  let answer;
  const requests = stubFrappe(
    () => new Promise((resolve) => (answer = resolve))
  );
  const first = language.switchLanguage('sw');
  await new Promise((resolve) => setTimeout(resolve));
  assert.ok(getLanguageMenu().submenu.every(({ disabled }) => disabled));
  assert.equal(await language.switchLanguage('sw'), false);
  answer({ message: null });
  await first;
  assert.equal(requests.length, 1);
});

// covers: AC-1a
test('with unsaved work a switch asks first, and Cancel keeps everything', async () => {
  const requests = stubFrappe(() => ({ message: null }));
  unregister = language.registerUnsavedWork(() => true);
  const titles = [];
  dialog.confirm = ({ title, actions }) => {
    titles.push(title);
    void actions.find(({ label }) => label === 'Cancel').onClick();
  };
  assert.equal(await language.switchLanguage('sw'), false);
  assert.deepEqual(titles, [
    'You have unsaved changes. Switch language and lose them?',
  ]);
  assert.equal(requests.length, 0);
  assert.equal(reloads, 0);

  dialog.confirm = ({ actions }) =>
    void actions.find(({ label }) => label === 'Switch language').onClick();
  assert.equal(await language.switchLanguage('sw'), true);
  assert.equal(requests.length, 1);
  assert.equal(reloads, 1);
});

// covers: AC-1a
test('a new form counts as unsaved only once it was edited', () => {
  assert.equal(language.isFormUnsaved(null), false);
  const doc = { dirty: true, notInserted: true, _edits: 0 };
  assert.equal(language.isFormUnsaved(doc), false);
  assert.equal(language.isFormUnsaved({ ...doc, _edits: 1 }), true);
  assert.equal(
    language.isFormUnsaved({ dirty: true, notInserted: false, _edits: 0 }),
    true
  );
  assert.equal(
    language.isFormUnsaved({ dirty: false, notInserted: false, _edits: 3 }),
    false
  );
});

// covers: AC-1a, AC-6
test('another tab reloads at once, or once its unsaved work is cleared', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] });
  language.listenForLanguageChange();
  assert.equal(channels.length, 1);
  const [channel] = channels;

  channel.onmessage({ data: { language: 'sw' } });
  assert.equal(reloads, 1);

  let unsaved = true;
  unregister = language.registerUnsavedWork(() => unsaved);
  channel.onmessage({ data: { language: 'sw' } });
  t.mock.timers.tick(3_000);
  assert.equal(reloads, 1);
  unsaved = false;
  t.mock.timers.tick(1_000);
  assert.equal(reloads, 2);
});

// covers: AC-12, AC-2, AC-4 (the setup wizard lists the same languages as the app menu)
test('the setup wizard offers every enabled language, the draft one labelled', () => {
  assert.equal(language.getCurrentLanguage(), 'en');
  assert.deepEqual(language.getLanguageSelectOptions(), [
    { value: 'en', label: 'English' },
    { value: 'sw', label: 'Kiswahili · Rasimu' },
  ]);

  // A user whose language a Manager has since disabled still sees it chosen.
  window.frappe.boot.books.language.current = 'fr';
  assert.equal(language.getCurrentLanguage(), 'fr');
  assert.deepEqual(
    language.getLanguageSelectOptions().map(({ value }) => value),
    ['en', 'sw', 'fr']
  );
});

// covers: AC-12 (with no boot block the wizard still opens, in English)
test('the setup wizard falls back to English without a language boot', () => {
  delete window.frappe.boot.books.language;
  assert.equal(language.getCurrentLanguage(), 'en');
  assert.deepEqual(language.getLanguageSelectOptions(), []);
});
