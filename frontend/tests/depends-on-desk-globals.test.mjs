import assert from 'node:assert/strict';
import test from 'node:test';
import { evaluateCondition } from '../src/frappe/dependsOn.ts';

// Conditions copied from Frappe's own User DocType, which threw on /books.
test('conditions see the desk globals that core DocTypes use', () => {
  globalThis.frappe = { boot: { user: { name: 'ana@example.com' } } };
  try {
    const user = { name: 'ana@example.com', user_type: 'System User' };
    assert.equal(
      evaluateCondition('eval:doc.name == frappe.session.user', user),
      true
    );
    assert.equal(
      evaluateCondition(
        'eval:in_list(["System User", "Website User"], doc.user_type)',
        user
      ),
      true
    );
    assert.equal(
      evaluateCondition('eval:cint(doc.enabled)', { enabled: '1' }),
      true
    );
    assert.equal(
      evaluateCondition('eval:flt(doc.rate) > 2', { rate: '2.5' }),
      true
    );
  } finally {
    delete globalThis.frappe;
  }
});

test('one condition that still fails hides its field instead of breaking the form', () => {
  assert.equal(evaluateCondition('eval:frappe.user.has_role("x")', {}), false);
});
