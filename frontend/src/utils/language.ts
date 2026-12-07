import { t } from 'fyo';
import { Badge, type DropdownOptions } from 'frappe-ui';
import type { SelectOption } from 'schemas/types';
import type { FrappeDoc } from 'src/frappe/document';
import { call } from 'src/web/api';
import { h, ref } from 'vue';
import { track } from './analytics';
import { showDialog, showToast } from './interactive';

/** One language the picker lists, from `bootinfo.books.language` (spec 0033 AC-2, AC-3, AC-4). */
export interface LanguageOption {
  code: string;
  /** The language's own name for itself, so it is not translated. */
  name: string;
  /** A disabled language is listed only while it is the user's current one, and can't be picked. */
  enabled: boolean;
  draft: boolean;
}

/** `bootinfo.books.language`, built by `frappe_books.language.boot_block`. */
export interface LanguageBoot {
  current: string;
  /** "Draft" translated with its own context, so it never reads as the document status (AC-4). */
  draft_label: string;
  options: LanguageOption[];
}

/** Every /books tab in this browser listens here, so no tab stays in the old language (AC-6). */
export const LANGUAGE_CHANNEL = 'books-language';
const SET_MY_LANGUAGE = 'frappe_books.language.set_my_language';
/** How often a tab with unsaved work looks again before it follows a change made in another tab. */
const RELOAD_RETRY_MS = 1_000;

/** While a save runs the language items are disabled, so a double tap sends one request (AC-7). */
export const savingLanguage = ref(false);

const unsavedWorkChecks = new Set<() => boolean>();
let channel: BroadcastChannel | null = null;
let waitingToReload: ReturnType<typeof setInterval> | null = null;

function languageBoot(): LanguageBoot | undefined {
  return globalThis.window?.frappe?.boot?.books?.language ?? undefined;
}

/**
 * Lets a screen say it holds work a reload would lose: the open form, the POS cart (AC-1a).
 * Returns the function that removes the check again.
 */
export function registerUnsavedWork(check: () => boolean): () => void {
  unsavedWorkChecks.add(check);
  return () => unsavedWorkChecks.delete(check);
}

export function hasUnsavedWork(): boolean {
  return [...unsavedWorkChecks].some((check) => check());
}

/** A form's edits not yet saved. A new form counts only once the user changed something. */
export function isFormUnsaved(doc: FrappeDoc | null | undefined): boolean {
  if (!doc?.dirty) {
    return false;
  }
  return !doc.notInserted || doc._edits > 0;
}

/** The app menu's Language submenu: every listed language, the current one marked (AC-1 to AC-4). */
export function getLanguageItems(): DropdownOptions {
  const boot = languageBoot();
  if (!boot) {
    return [];
  }

  const badge = () =>
    h(Badge, { label: boot.draft_label, theme: 'amber', size: 'sm' });
  return boot.options.map((option) => ({
    label: option.name,
    selected: option.code === boot.current,
    disabled: !option.enabled || savingLanguage.value,
    slots: option.draft ? { suffix: badge } : undefined,
    onClick: () => void switchLanguage(option.code),
  }));
}

/** The language the page loaded in: the user's own, else the site's, else English (AC-12). */
export function getCurrentLanguage(): string {
  return languageBoot()?.current || 'en';
}

/**
 * The setup wizard's Language select: the same languages as the app menu (AC-2, AC-12). A select
 * can't hold a badge, so a draft language carries the translated Draft label in its name (AC-4).
 * Picking the current one, even a disabled one, is a no op in `switchLanguage`.
 */
export function getLanguageSelectOptions(): SelectOption[] {
  const boot = languageBoot();
  if (!boot) {
    return [];
  }

  return boot.options
    .filter((option) => option.enabled || option.code === boot.current)
    .map((option) => ({
      value: option.code,
      label: option.draft
        ? `${option.name} · ${boot.draft_label}`
        : option.name,
    }));
}

/**
 * Saves `code` as the signed in user's own language, then reloads this tab and tells the others
 * (AC-1, AC-6). Returns whether it switched.
 */
export async function switchLanguage(code: string): Promise<boolean> {
  const boot = languageBoot();
  if (savingLanguage.value || !boot || code === boot.current) {
    return false;
  }
  if (hasUnsavedWork() && !(await confirmLosingUnsavedWork())) {
    return false;
  }

  savingLanguage.value = true;
  try {
    await call(SET_MY_LANGUAGE, { language: code });
  } catch (error) {
    savingLanguage.value = false;
    showToast({ type: 'error', message: getSaveErrorMessage(error) });
    return false;
  }

  track('language_changed', { language: code });
  getChannel()?.postMessage({ language: code });
  reloadPage();
  return true;
}

/** Called once at start up: another tab's change reloads this one, after its unsaved work (AC-1a, AC-6). */
export function listenForLanguageChange(): void {
  const languageChannel = getChannel();
  if (languageChannel) {
    languageChannel.onmessage = () => reloadWhenNoUnsavedWork();
  }
}

function reloadWhenNoUnsavedWork(): void {
  if (!hasUnsavedWork()) {
    reloadPage();
    return;
  }
  if (waitingToReload) {
    return;
  }
  waitingToReload = setInterval(() => {
    if (hasUnsavedWork()) {
      return;
    }
    clearInterval(waitingToReload!);
    waitingToReload = null;
    reloadPage();
  }, RELOAD_RETRY_MS);
}

/** One channel per tab: a channel never hears its own message, so this tab doesn't reload twice. */
function getChannel(): BroadcastChannel | null {
  if (!channel && typeof BroadcastChannel !== 'undefined') {
    channel = new BroadcastChannel(LANGUAGE_CHANNEL);
  }
  return channel;
}

/** Keeps the current URL, so the user lands on the same route in the new language. */
function reloadPage(): void {
  window.location.reload();
}

async function confirmLosingUnsavedWork(): Promise<boolean> {
  const answer = await showDialog({
    title: t`You have unsaved changes. Switch language and lose them?`,
    type: 'warning',
    buttons: [
      { label: t`Switch language`, action: () => true, isPrimary: true },
      { label: t`Cancel`, action: () => false, isEscape: true },
    ],
  });
  return answer === true;
}

/** The server's own message when it answered (translated there), else a connection message. */
function getSaveErrorMessage(error: unknown): string {
  const serverError = error as {
    excType?: string;
    status?: number;
    message?: string;
  };
  if ((serverError.excType || serverError.status) && serverError.message) {
    return serverError.message;
  }
  return t`Your language could not be changed. Check your connection and try again.`;
}
