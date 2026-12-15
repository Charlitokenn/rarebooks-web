import assert from 'node:assert/strict';
import { test, after, beforeEach } from 'node:test';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

// spec 0033 AC-18: month and weekday names follow the user's language, through
// one `books` dayjs locale (frappe-ui's pickers) and luxon's default locale.
const frontend = fileURLToPath(new URL('..', import.meta.url));
const datePicker = 'node_modules/frappe-ui/src/components/DatePicker';

const directory = await mkdtemp(path.join(tmpdir(), 'books-date-names-'));
after(() => rm(directory, { recursive: true, force: true }));
const output = path.join(directory, 'date-names.cjs');
await build({
  absWorkingDir: frontend,
  stdin: {
    contents: `
      export * from './src/utils/dateNames';
      export { monthLabels, weekdayLabels, generateWeeks } from './${datePicker}/utils';
      export { useDateCoercion } from './${datePicker}/composables';
      export { dayjs } from './node_modules/frappe-ui/src/utils/dayjs';
      export { DateTime, Settings } from 'luxon';
    `,
    resolveDir: frontend,
  },
  bundle: true,
  platform: 'node',
  format: 'cjs',
  outfile: output,
  plugins: [
    {
      // The same dayjs instance the pickers use, without frappe-ui's components.
      name: 'frappe-ui-dayjs',
      setup(builder) {
        builder.onResolve({ filter: /^frappe-ui$/ }, () => ({
          path: path.join(
            frontend,
            'node_modules/frappe-ui/src/utils/dayjs.ts'
          ),
        }));
      },
    },
  ],
});
const {
  dateLocale,
  monthNames,
  setDateNames,
  monthLabels,
  weekdayLabels,
  generateWeeks,
  useDateCoercion,
  dayjs,
  DateTime,
  Settings,
} = createRequire(import.meta.url)(output);

const SWAHILI = {
  'S:weekday initial: Sunday': 'J',
  'M:weekday initial: Monday': 'J',
  'T:weekday initial: Tuesday': 'J',
  'W:weekday initial: Wednesday': 'J',
  'T:weekday initial: Thursday': 'A',
  'F:weekday initial: Friday': 'I',
  'S:weekday initial: Saturday': 'J',
};
const swahili = (text, _args, context) => SWAHILI[`${text}:${context}`] ?? text;

beforeEach(() => {
  Settings.defaultLocale = undefined;
  Settings.defaultNumberingSystem = undefined;
});

test('Swahili month names in the picker and luxon dates', () => {
  setDateNames('sw', swahili);

  assert.equal(dayjs.locale(), 'books');
  assert.deepEqual(monthLabels(), [
    'Jan',
    'Feb',
    'Mac',
    'Apr',
    'Mei',
    'Jun',
    'Jul',
    'Ago',
    'Sep',
    'Okt',
    'Nov',
    'Des',
  ]);
  assert.equal(dayjs('2026-03-05').format('MMM DD, YYYY'), 'Mac 05, 2026');
  // A list's Date column, with the default date_format `MMM d, y`.
  assert.equal(
    DateTime.fromISO('2026-03-05').toFormat('MMM d, y'),
    'Mac 5, 2026'
  );
  // The chart axes.
  assert.equal(DateTime.fromISO('2026-08-01').toFormat('MMM yy'), 'Ago 26');
});

test('weekday headers are the translated initials, Sunday first', () => {
  setDateNames('sw', swahili);
  assert.deepEqual(weekdayLabels(), ['J', 'J', 'J', 'J', 'A', 'I', 'J']);

  // The grid still starts on Sunday: 1 March 2026 was a Sunday.
  const firstWeek = generateWeeks(2026, 2)[0];
  assert.equal(firstWeek[0].date.format('YYYY-MM-DD'), '2026-03-01');
  assert.equal(firstWeek[0].date.day(), 0);
});

test('an English user sees the names as before', () => {
  setDateNames('en');
  assert.deepEqual(monthLabels(), [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ]);
  assert.deepEqual(weekdayLabels(), ['S', 'M', 'T', 'W', 'T', 'F', 'S']);
  assert.equal(
    DateTime.fromISO('2026-03-05').toFormat('MMM d, y'),
    'Mar 5, 2026'
  );
});

test('the three typed forms pick the same date (AC-18)', () => {
  setDateNames('sw', swahili);
  const coerce = useDateCoercion(() => 'MMM DD, YYYY');
  for (const typed of [
    'Mac 5, 2026',
    'Mac 05, 2026',
    'Mar 5, 2026',
    '2026-03-05',
  ]) {
    assert.equal(coerce(typed)?.format('YYYY-MM-DD'), '2026-03-05', typed);
  }
});

test('digits stay Latin, for Arabic too (AC-9)', () => {
  setDateNames('ar');
  const shown = DateTime.fromISO('2026-03-05').toFormat('d MMM y');
  assert.match(shown, /^5 \S+ 2026$/);
  assert.ok(monthNames('ar', 'short').every((name) => !/\d/.test(name)));
});

test('a language Intl does not know falls back to English, never the browser', () => {
  assert.equal(dateLocale('sw'), 'sw');
  assert.equal(dateLocale('pt-BR'), 'pt-BR');
  assert.equal(dateLocale(undefined), 'en');
  assert.equal(dateLocale('not a tag!'), 'en');

  setDateNames('not a tag!');
  assert.equal(Settings.defaultLocale, 'en');
  assert.equal(monthLabels()[2], 'Mar');
});
