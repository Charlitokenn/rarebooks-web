import { readFileSync } from 'node:fs';
import path from 'node:path';
import type { Page } from '@playwright/test';

// The matching rules of the Swahili walk (spec 0033 AC-14): which English
// strings count as left untranslated, and how a screen's chrome text is read.

const REPO = path.resolve(__dirname, '../../../..');
const FIXTURES = path.resolve(__dirname, '../fixtures');
export const WHERE_FILE = path.join(FIXTURES, 'translation-where.json');
const ALLOWLIST_FILE = path.join(FIXTURES, 'translation-allowlist.json');

export type PoEntry = { msgid: string; context: string | null; msgstr: string };

/** Reads a .po or .pot file into its entries (no plurals; RareBooks has none). */
export function parsePo(text: string): PoEntry[] {
  const entries: PoEntry[] = [];
  let current: Partial<Record<'msgctxt' | 'msgid' | 'msgstr', string>> = {};
  let field: 'msgctxt' | 'msgid' | 'msgstr' | null = null;

  const flush = () => {
    if (current.msgid) {
      entries.push({
        msgid: current.msgid,
        context: current.msgctxt ?? null,
        msgstr: current.msgstr ?? '',
      });
    }
    current = {};
    field = null;
  };

  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) {
      if (!line && field) flush();
      continue;
    }
    const keyed = /^(msgctxt|msgid|msgstr)(?:\[0\])? (".*")$/.exec(line);
    if (keyed) {
      if (
        keyed[1] === 'msgctxt' ||
        (keyed[1] === 'msgid' && field === 'msgstr')
      ) {
        flush();
      }
      field = keyed[1] as typeof field;
      current[field!] = unquote(keyed[2]);
    } else if (line.startsWith('"') && field) {
      current[field] += unquote(line);
    } else if (/^msg(id_plural|str\[\d+\])/.test(line)) {
      field = null;
    }
  }
  flush();
  return entries;
}

function unquote(quoted: string): string {
  return JSON.parse(quoted.replace(/\\'/g, "'")) as string;
}

/** Reads Frappe's `source,translation[,context]` CSV. */
export function parseTranslationCsv(text: string): PoEntry[] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (char === '"') {
        quoted = false;
      } else {
        cell += char;
      }
    } else if (char === '"') {
      quoted = true;
    } else if (char === ',') {
      row.push(cell);
      cell = '';
    } else if (char === '\n') {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = '';
    } else if (char !== '\r') {
      cell += char;
    }
  }
  if (cell || row.length) rows.push([...row, cell]);
  return rows
    .filter((r) => r.length >= 2 && r[0])
    .map(([msgid, msgstr, context]) => ({
      msgid,
      msgstr,
      context: context || null,
    }));
}

const squash = (text: string) => text.replace(/\s+/g, ' ').trim();

/** Frappe's main.pot: from the bench when one is set, else the installed app next to this repo. */
function frappePotPath(): string {
  const bench = process.env.BOOKS_FILTER_TEST_BENCH;
  return bench
    ? path.join(bench, 'apps/frappe/frappe/locale/main.pot')
    : path.resolve(REPO, '../frappe/frappe/locale/main.pot');
}

/**
 * A whole text match for a string with `{0}` placeholders, each matching any
 * text. None for a string with too little fixed text to tell it apart.
 */
function placeholderPattern(text: string): RegExp | undefined {
  if (!/\{\d+\}/.test(text)) return undefined;
  const literal = text.replace(/\{\d+\}/g, '');
  if ((literal.match(/\p{L}/gu) ?? []).length < 4) return undefined;
  const source = text
    .split(/\{\d+\}/)
    .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join('.+?');
  return new RegExp(`^${source}$`, 'u');
}

export type Matcher = ReturnType<typeof buildMatcher>;

/**
 * The English that must not show: every msgid of either main.pot, except
 * those whose Swahili is the same word (brands, codes such as "POS").
 * `sources` maps each shown Swahili text back to its msgids, for the review
 * sheet's `where`.
 */
export function buildMatcher() {
  const read = (file: string) => readFileSync(file, 'utf8');
  const books = parsePo(read(path.join(REPO, 'frappe_books/locale/main.pot')));
  const frappe = parsePo(read(frappePotPath()));
  // sw.csv holds core and frappe-ui strings that may be in neither pot.
  const core = parseTranslationCsv(
    read(path.join(REPO, 'frappe_books/translations/sw.csv'))
  );
  const swahili = [
    ...parsePo(read(path.join(REPO, 'frappe_books/locale/sw.po'))),
    ...core,
  ].filter((entry) => entry.msgstr.trim());

  const sameWord = new Set<string>();
  const differs = new Set<string>();
  const sources = new Map<string, Set<string>>();
  const sourcePatterns: { source: string; pattern: RegExp }[] = [];
  for (const { msgid, msgstr, context } of swahili) {
    const key = squash(msgid);
    (squash(msgstr) === key ? sameWord : differs).add(key);
    const shown = squash(msgstr);
    const source = context ? `${msgid}:${context}` : msgid;
    const pattern = placeholderPattern(shown);
    if (pattern) {
      sourcePatterns.push({ source, pattern });
    } else {
      if (!sources.has(shown)) sources.set(shown, new Set());
      sources.get(shown)!.add(source);
    }
  }

  const plain = new Set<string>();
  const patterns: { msgid: string; pattern: RegExp }[] = [];
  for (const { msgid } of [...books, ...frappe, ...core]) {
    const key = squash(msgid);
    // Same word in both languages, and nothing else says otherwise: never flagged.
    if (sameWord.has(key) && !differs.has(key)) continue;
    // Markup and bare placeholders can't be matched as screen text.
    if (/[<>]/.test(key) || !/[A-Za-z]{2}/.test(key)) continue;
    if (/\{\d+\}/.test(key)) {
      const pattern = placeholderPattern(key);
      if (pattern) patterns.push({ msgid: key, pattern });
    } else {
      plain.add(key);
    }
  }

  return {
    /** The msgid this text shows untranslated, if any. */
    match(text: string): string | undefined {
      const key = squash(text);
      if (plain.has(key)) return key;
      return patterns.find(({ pattern }) => pattern.test(key))?.msgid;
    },
    /** The msgids whose Swahili is this text. */
    sourcesOf(text: string): string[] {
      const key = squash(text);
      return [
        ...(sources.get(key) ?? []),
        ...sourcePatterns
          .filter(({ pattern }) => pattern.test(key))
          .map(({ source }) => source),
      ];
    },
  };
}

type Allowlist = Record<string, string[]>;

/** Brand names and true data, keyed by msgid, with the routes they may show on (`*` for all). */
export function loadAllowlist(): Allowlist {
  const raw = JSON.parse(read(ALLOWLIST_FILE)) as Record<string, unknown>;
  return Object.fromEntries(
    Object.entries(raw).filter(([key]) => !key.startsWith('//'))
  ) as Allowlist;

  function read(file: string) {
    return readFileSync(file, 'utf8');
  }
}

export function isAllowed(allowlist: Allowlist, msgid: string, route: string) {
  const routes = allowlist[msgid];
  return Boolean(routes?.some((r) => r === '*' || r === route));
}

/** A route with record names taken out, e.g. `/edit/SalesInvoice/:name`. */
export function routeTemplate(url: string): string {
  const { pathname, hash } = new URL(url);
  const route =
    decodeURIComponent(hash ? hash.slice(1) : pathname)
      .split('?')[0]
      .replace(/^\/books(?=\/|$)/, '') || '/';
  return route
    .replace(/^(\/(?:edit|print)\/[^/]+)\/.+$/, '$1/:name')
    .replace(/^(\/template-builder)\/.+$/, '$1/:name')
    .replace(/^(\/list\/[^/]+)\/.+$/, '$1');
}

export type ScreenText = {
  text: string;
  kind: 'text' | 'attribute';
  /** A short element path, so a finding can be found on the screen. */
  at: string;
};

/**
 * Every visible chrome text on the page: text nodes, plus `placeholder`,
 * `title` and `aria-label`. Data areas are left out: table and list cell
 * values, input values, and anything inside `[data-books-data]`.
 */
export async function readScreenText(page: Page): Promise<ScreenText[]> {
  // Print previews render in an iframe, so every frame is read (AC-13).
  const frames = page.frames();
  const texts: ScreenText[] = [];
  for (const frame of frames) {
    texts.push(
      ...(await frame
        .evaluate(() => {
          if (!document.body) return [];
          const DATA =
            // Chart legends list series names: data such as account names, while
            // chrome series names go through `t` and are caught as a miss.
            '[data-books-data], td, [role="cell"], [role="gridcell"], textarea, input, select, .ql-editor, [contenteditable="true"], .cm-editor, [data-slot="chart-legend"], [data-slot="list-cell"]';
          const found: {
            text: string;
            kind: 'text' | 'attribute';
            at: string;
          }[] = [];
          const pathOf = (el: Element | null) => {
            const parts: string[] = [];
            for (let i = 0; el && el !== document.body && i < 4; i++) {
              const id =
                el.getAttribute('data-testid') ?? el.getAttribute('data-slot');
              parts.unshift(el.tagName.toLowerCase() + (id ? `[${id}]` : ''));
              el = el.parentElement;
            }
            return parts.join(' > ');
          };
          const visible = (el: Element) =>
            (el as HTMLElement).checkVisibility?.({
              opacityProperty: true,
              visibilityProperty: true,
            }) ?? true;

          const walker = document.createTreeWalker(
            document.body,
            NodeFilter.SHOW_TEXT
          );
          for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            const text = node.textContent?.trim();
            const parent = node.parentElement;
            if (!text || !parent) continue;
            if (parent.closest('script, style, noscript, template, svg'))
              continue;
            if (parent.closest(DATA) || !visible(parent)) continue;
            found.push({ text, kind: 'text', at: pathOf(parent) });
          }
          for (const el of document.querySelectorAll(
            '[placeholder], [title], [aria-label]'
          )) {
            if (el.closest(DATA) || !visible(el)) continue;
            for (const name of ['placeholder', 'title', 'aria-label']) {
              const value = el.getAttribute(name)?.trim();
              if (value) {
                found.push({ text: value, kind: 'attribute', at: pathOf(el) });
              }
            }
          }
          return found;
        })
        .catch(() => [] as ScreenText[]))
    );
  }
  return texts;
}

export type Finding = {
  msgid: string;
  text: string;
  route: string;
  how: string;
  at?: string;
};

/** Records what a screen shows: English left (findings) and Swahili seen (where). */
export class WalkRecord {
  findings: Finding[] = [];
  where = new Map<string, Set<string>>();

  constructor(
    private matcher: Matcher,
    private allowlist: Allowlist
  ) {}

  async scan(page: Page, label = '') {
    const route = routeTemplate(page.url()) + (label ? ` (${label})` : '');
    const plainRoute = routeTemplate(page.url());
    for (const { text, kind, at } of await readScreenText(page)) {
      for (const source of this.matcher.sourcesOf(text)) {
        if (!this.where.has(source)) this.where.set(source, new Set());
        this.where.get(source)!.add(plainRoute);
      }
      const msgid = this.matcher.match(text);
      if (msgid && !isAllowed(this.allowlist, msgid, plainRoute)) {
        this.addFinding({ msgid, text, route, how: kind, at });
      }
    }
    const misses = await page.evaluate(() => {
      const list = (window as { __booksTranslationMisses?: unknown[] })
        .__booksTranslationMisses;
      return (list?.splice(0) ?? []) as { msgid: string }[];
    });
    for (const { msgid } of misses) {
      if (!isAllowed(this.allowlist, msgid, plainRoute)) {
        this.addFinding({ msgid, text: msgid, route, how: 't miss' });
      }
    }
  }

  private addFinding(finding: Finding) {
    const seen = this.findings.some(
      (f) => f.msgid === finding.msgid && f.route === finding.route
    );
    if (!seen) this.findings.push(finding);
  }

  report(): string {
    return this.findings
      .map(
        (f) =>
          `${f.route} [${f.how}] ${JSON.stringify(f.msgid)}` +
          (f.at ? ` at ${f.at}` : '')
      )
      .join('\n');
  }
}

/** The init script that turns the `t` miss recorder on. */
export const RECORD_MISSES = () => {
  (
    window as { __booksTranslationMisses?: unknown[] }
  ).__booksTranslationMisses = [];
};
