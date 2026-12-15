import { LanguageMap, UnknownMap } from 'utils/types';
import {
  getIndexFormat,
  getIndexList,
  getSnippets,
  getWhitespaceSanitized,
} from '../../utils/translationHelpers';
import { ValueError } from './errors';

export type TranslationArgs = boolean | number | string;
export type TranslationLiteral = TemplateStringsArray | TranslationArgs;

export class TranslationString {
  args: TranslationLiteral[];
  argList?: TranslationArgs[];
  strList?: string[];
  context?: string;
  languageMap?: LanguageMap;

  constructor(...args: TranslationLiteral[]) {
    this.args = args;
  }

  get s() {
    return this.toString();
  }

  ctx(context?: string) {
    this.context = context;
    return this;
  }

  #formatArg(arg: string | number | boolean) {
    return String(arg ?? '');
  }

  #translate() {
    let indexFormat = getIndexFormat(this.args[0] as string);
    indexFormat = getWhitespaceSanitized(indexFormat);

    const entry = this.languageMap![indexFormat];
    if (!entry) recordMiss(indexFormat);
    const translatedIndexFormat = entry?.translation ?? indexFormat;

    this.argList = getIndexList(translatedIndexFormat).map(
      (i) => this.argList![i]
    );
    this.strList = getSnippets(translatedIndexFormat);
  }

  #stitch() {
    if (!((this.args[0] as unknown) instanceof Array)) {
      throw new ValueError(
        `invalid args passed to TranslationString ${String(
          this.args
        )} of type ${typeof this.args[0]}`
      );
    }

    this.strList = this.args[0] as unknown as string[];
    this.argList = this.args.slice(1) as TranslationArgs[];

    if (this.languageMap) {
      this.#translate();
    }

    return this.strList
      .map((s, i) => s + this.#formatArg(this.argList![i]))
      .join('')
      .replace(/\s+/g, ' ')
      .trim();
  }

  toString() {
    return this.#stitch();
  }

  toJSON() {
    return this.#stitch();
  }

  valueOf() {
    return this.#stitch();
  }
}

/**
 * Records a t tag string with no entry in the language map, for the translation
 * walk (spec 0033 AC-14). The walk sets `window.__booksTranslationMisses` to an
 * array with an init script; everywhere else it is unset and this does nothing.
 */
function recordMiss(indexFormat: string) {
  const misses = (
    globalThis as { __booksTranslationMisses?: unknown }
  ).__booksTranslationMisses;
  if (!Array.isArray(misses)) return;
  // Report the msgid as main.pot holds it, with Frappe's {0} placeholders.
  const msgid = indexFormat.replace(/\$\{(\d+)\}/g, '{$1}');
  const route =
    typeof location === 'undefined' ? '' : location.pathname + location.hash;
  misses.push({ msgid, route });
}

export function T(...args: string[]): TranslationString {
  return new TranslationString(...args);
}

export function t(...args: TranslationLiteral[]): string {
  return new TranslationString(...args).s;
}

/** A stored value, like a country's name, in the user's language, as Frappe's `_()` gives it. */
export function translateValue(value: string): string {
  return TranslationString.prototype.languageMap?.[value]?.translation ?? value;
}

export function setLanguageMapOnTranslationString(
  languageMap: LanguageMap | undefined
) {
  TranslationString.prototype.languageMap = languageMap;
}

export function translateSchema(
  map: UnknownMap | UnknownMap[],
  languageMap: LanguageMap,
  translateables: string[]
) {
  if (Array.isArray(map)) {
    for (const item of map) {
      translateSchema(item, languageMap, translateables);
    }
    return;
  }

  if (typeof map !== 'object') {
    return;
  }

  for (const key of Object.keys(map)) {
    const value = map[key];
    if (
      typeof value === 'string' &&
      translateables.includes(key) &&
      languageMap[value]?.translation
    ) {
      map[key] = languageMap[value].translation;
    }

    if (typeof value !== 'object') {
      continue;
    }

    translateSchema(
      value as UnknownMap | UnknownMap[],
      languageMap,
      translateables
    );
  }
}
