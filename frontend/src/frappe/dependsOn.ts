/** Values as Frappe's form scripts see them: raw values, and `__islocal` on a new document. */
export type EvalDoc = Record<string, unknown>;

type Expression = (
  doc: EvalDoc,
  parent: EvalDoc,
  ...helpers: unknown[]
) => unknown;

/**
 * The desk globals that DocType conditions use, such as `frappe.session.user`
 * on User and `in_list` and `cint` on many core DocTypes. /books has no desk,
 * so without these a condition throws and the whole form fails to open.
 */
const HELPER_NAMES = ['frappe', 'in_list', 'cint', 'flt'];

function getHelpers(): unknown[] {
  type Page = { frappe?: { boot?: { user?: { name?: string } } } };
  const page = (globalThis as Page).frappe;
  const frappe = {
    ...page,
    session: { user: page?.boot?.user?.name ?? 'Guest' },
  };
  return [frappe, inList, cint, flt];
}

function inList(list: unknown, item: unknown): boolean {
  return Array.isArray(list) && list.includes(item);
}

function cint(value: unknown, fallback = 0): number {
  if (value === true) {
    return 1;
  }
  const number = parseInt(String(value), 10);
  return Number.isNaN(number) ? fallback : number;
}

function flt(value: unknown, fallback = 0): number {
  const number = parseFloat(String(value));
  return Number.isNaN(number) ? fallback : number;
}

const expressions = new Map<string, Expression>();

/**
 * Evaluates a DocField condition (depends_on and the like) the way Frappe's
 * form does: `eval:<expression>` over `doc` and `parent`, or a fieldname
 * whose value must be set. Only decides what the form shows; the server
 * enforces its own rules.
 */
export function evaluateCondition(
  condition: string | undefined,
  doc: EvalDoc,
  parent?: EvalDoc
): boolean {
  if (!condition) {
    return true;
  }

  if (condition.startsWith('eval:')) {
    try {
      return !!getExpression(condition.slice(5))(
        doc,
        parent ?? {},
        ...getHelpers()
      );
    } catch (error) {
      // One condition this page can't evaluate must not stop the whole form
      // from opening; the server still enforces its own rules.
      console.error(`Could not evaluate "${condition}"`, error);
      return false;
    }
  }

  return hasValue(doc[condition]);
}

/** An expression compiled once, as forms evaluate it on every render. */
function getExpression(source: string): Expression {
  let expression = expressions.get(source);
  if (!expression) {
    // Conditions come from DocType meta, which only administrators change.
    expression = new Function(
      'doc',
      'parent',
      ...HELPER_NAMES,
      `return (${source});`
    ) as Expression;
    expressions.set(source, expression);
  }

  return expression;
}

function hasValue(value: unknown): boolean {
  return Array.isArray(value) ? value.length > 0 : !!value;
}
