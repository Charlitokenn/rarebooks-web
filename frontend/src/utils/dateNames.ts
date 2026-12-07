import { dayjs } from 'frappe-ui';
import { Settings } from 'luxon';

type Translate = (
  text: string,
  args?: unknown[] | null,
  context?: string
) => string;

/** The name of the dayjs locale /books builds at boot (spec 0033 AC-18). */
export const BOOKS_DAYJS_LOCALE = 'books';

/**
 * The language tag dates are named in: the user's language when Intl knows
 * it, else English. Never the browser's, which is what Intl falls back to on
 * its own (AC-18: "a language Intl doesn't know falls back to English").
 */
export function dateLocale(lang: string | undefined): string {
  const code = (lang || 'en').trim();
  try {
    return Intl.DateTimeFormat.supportedLocalesOf([code]).length ? code : 'en';
  } catch {
    // A malformed tag throws a RangeError.
    return 'en';
  }
}

/** The twelve month names in `locale`, January first, with Latin digits. */
export function monthNames(locale: string, width: 'long' | 'short'): string[] {
  const format = new Intl.DateTimeFormat(`${locale}-u-nu-latn`, {
    month: width,
    timeZone: 'UTC',
  });
  // Mid month in UTC, so no time zone offset can move a name to its neighbour.
  return Array.from({ length: 12 }, (_, month) =>
    format.format(new Date(Date.UTC(2026, month, 15)))
  );
}

/**
 * The seven weekday column headers, Sunday first. Each has its own context,
 * so the two "S" and the two "T" never share a translation (AC-18).
 */
export function weekdayInitials(__: Translate): string[] {
  return [
    __('S', null, 'weekday initial: Sunday'),
    __('M', null, 'weekday initial: Monday'),
    __('T', null, 'weekday initial: Tuesday'),
    __('W', null, 'weekday initial: Wednesday'),
    __('T', null, 'weekday initial: Thursday'),
    __('F', null, 'weekday initial: Friday'),
    __('S', null, 'weekday initial: Saturday'),
  ];
}

/**
 * Month and weekday names follow the signed in user's language (boot `lang`),
 * never the site locale or the browser (spec 0033 AC-18). Called once at boot,
 * after the translations load and before any screen mounts, so every screen
 * agrees. Only words change: the week still starts on Sunday, digits stay
 * Latin, and formats still come from Books System Settings (AC-9).
 */
export function setDateNames(
  lang: string | undefined,
  translate: Translate = (text) => text
): void {
  const locale = dateLocale(lang);

  // frappe-ui's pickers format, parse ("Mac 5, 2026") and label their grid
  // through this one global dayjs locale (its `monthsShort`, `weekdaysMin`).
  dayjs.locale({
    ...dayjs.Ls.en,
    name: BOOKS_DAYJS_LOCALE,
    months: monthNames(locale, 'long'),
    monthsShort: monthNames(locale, 'short'),
    weekdaysMin: weekdayInitials(translate),
    weekStart: 0,
  });

  // Every date /books shows through luxon `toFormat` (lists, forms, reports,
  // chart axes) names its months in this locale, with Latin digits.
  Settings.defaultLocale = locale;
  Settings.defaultNumberingSystem = 'latn';
}
