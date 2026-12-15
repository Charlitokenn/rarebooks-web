import { setLanguageMapOnTranslationString } from 'fyo/utils/translation';
import type { LanguageMap } from 'utils/types';

type Translate = (
  text: string,
  args?: unknown[] | null,
  context?: string
) => string;

declare global {
  interface Window {
    /** Frappe style translate, read by the patched frappe-ui components (spec 0033 AC-11). */
    __?: Translate;
  }
}

export function useTranslations(messages: Record<string, string>): LanguageMap {
  const map: LanguageMap = {};
  for (const [source, translation] of Object.entries(messages)) {
    if (!translation?.trim()) continue;
    // Frappe numbers placeholders as {0}; Books uses ${0}.
    const convert = (text: string) => text.replace(/(?<!\$)\{(\d+)\}/g, '$$$&');
    map[convert(source)] = { translation: convert(translation) };
  }
  setLanguageMapOnTranslationString(map);
  window.__ = createTranslate(messages);
  return map;
}

/**
 * Frappe's `__(text, args, context)` over the same boot messages the t tag reads:
 * the context entry (`text:context`) first, then the plain one, then the
 * English, with `{0}` placeholders filled from `args`. frappe-ui's fixed
 * strings go through it once the patch in `patches/` is applied (spec 0033 AC-11).
 */
export function createTranslate(messages: Record<string, string>): Translate {
  return (text, args, context) => {
    const found =
      (context ? messages[`${text}:${context}`] : undefined) || messages[text];
    if (!found?.trim()) recordMiss(text);
    const translated = found?.trim() ? found : text;
    if (!args?.length) return translated;
    return translated.replace(/\{(\d+)\}/g, (match, index: string) => {
      const arg = args[Number(index)];
      return arg === undefined ? match : String(arg);
    });
  };
}

/** The `__` side of the walk's miss record (spec 0033 AC-14); see `recordMiss` in fyo. */
function recordMiss(msgid: string) {
  const misses = (globalThis as { __booksTranslationMisses?: unknown })
    .__booksTranslationMisses;
  if (!Array.isArray(misses)) return;
  misses.push({ msgid, route: location.pathname + location.hash });
}
