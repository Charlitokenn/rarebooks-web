import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { setImmediate } from 'node:timers/promises';
import {
  call,
  errors,
  getDocuments,
  insertDocument,
} from './helpers/accounting.mjs';

const LOGIN_URL = '/login?redirect-to=%2Fbooks%2F';

before(() => {
  globalThis.window = { location: { hostname: 'books.localhost' } };
  globalThis.document = { cookie: 'user_id=Administrator; user_lang=en' };
});
after(() => {
  delete globalThis.window;
  delete globalThis.document;
});

function respondWith(status, excType) {
  const message = JSON.stringify({ message: 'Server says no' });
  globalThis.fetch = async () =>
    new Response(
      JSON.stringify({
        exc_type: excType,
        _server_messages: JSON.stringify([message]),
      }),
      { status }
    );
}

const cases = [
  [417, 'ValidationError', errors.ValidationError],
  [417, 'UniqueValidationError', errors.ValidationError],
  [417, 'MandatoryError', errors.MandatoryError],
  [409, 'DuplicateEntryError', errors.DuplicateEntryError],
  [417, 'LinkExistsError', errors.LinkValidationError],
  [417, 'TimestampMismatchError', errors.ConflictError],
  [403, 'PermissionError', errors.ForbiddenError],
  [404, 'DoesNotExistError', errors.NotFoundError],
];

for (const [status, excType, ErrorClass] of cases) {
  test(`${excType} becomes ${ErrorClass.name}`, async () => {
    respondWith(status, excType);
    const error = await call('method').catch((error) => error);
    assert.ok(error instanceof ErrorClass);
    assert.equal(error.message, 'Server says no');
    assert.equal(error.shouldStore, false);
  });
}

test('an unexpected server error stays a plain error', async () => {
  respondWith(500, 'ZeroDivisionError');
  const error = await call('method').catch((error) => error);
  assert.ok(!(error instanceof errors.BaseError));
  assert.equal(error.message, 'Server says no');
});

test('an unreachable server surfaces the network error', async () => {
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  const error = await call('method').catch((error) => error);
  assert.ok(error instanceof TypeError);
});

/** Where the request sent the browser, once it has had time to settle. */
async function getRedirect(request) {
  window.location.href = undefined;
  let settled = false;
  request.then(
    () => (settled = true),
    () => (settled = true)
  );
  await setImmediate();
  return { href: window.location.href, settled };
}

test('an expired session sends the user to log in, not to an error', async () => {
  respondWith(401, 'SessionExpired');
  const result = await getRedirect(call('method'));
  assert.deepEqual(result, { href: LOGIN_URL, settled: false });
});

test('a document request after a logout elsewhere sends the user to log in', async () => {
  globalThis.document.cookie = 'user_lang=en';
  globalThis.fetch = async () =>
    Response.json(
      { errors: [{ type: 'PermissionError', message: 'Not permitted' }] },
      { status: 403 }
    );

  const result = await getRedirect(getDocuments('Books Item', {}));

  globalThis.document.cookie = 'user_id=Administrator; user_lang=en';
  assert.deepEqual(result, { href: LOGIN_URL, settled: false });
});

test("a Guest session's refusal sends the user to log in", async () => {
  globalThis.document.cookie = 'user_id=Guest';
  respondWith(403, 'PermissionError');

  const result = await getRedirect(call('method'));

  globalThis.document.cookie = 'user_id=Administrator; user_lang=en';
  assert.deepEqual(result, { href: LOGIN_URL, settled: false });
});

test("a signed-in user's refusal stays an error", async () => {
  respondWith(403, 'PermissionError');
  const result = await getRedirect(call('method'));
  assert.deepEqual(result, { href: undefined, settled: true });
});

/** Answers a v2 request with each status in turn, and counts the requests. */
function respondInTurn(...answers) {
  const sent = [];
  globalThis.fetch = async (url, { body }) => {
    sent.push(body);
    const answer = answers[Math.min(sent.length, answers.length) - 1];
    if (answer instanceof Error) throw answer;
    const [status, type] = answer;
    const errors = type && [{ type, message: '' }];
    return new Response(JSON.stringify({ data: 'saved', errors }), { status });
  };
  return sent;
}

const ROLLED_BACK = [500, 'QueryDeadlockError'];

test('a save the database rolled back is sent again, unchanged', async () => {
  const sent = respondInTurn(ROLLED_BACK, ROLLED_BACK, [200]);
  assert.equal(await insertDocument('Books Sales Invoice', { a: 1 }), 'saved');
  assert.deepEqual(sent, Array(3).fill('{"a":1}'));
});

test('a save that keeps being rolled back ends with words for the user', async (context) => {
  context.mock.method(Math, 'random', () => 0);
  const sent = respondInTurn(ROLLED_BACK);
  const error = await insertDocument('Item', {}).catch((error) => error);
  assert.ok(error instanceof errors.ValidationError);
  assert.match(error.message, /changed at the same moment\. Try again/);
  assert.equal(sent.length, 6);
});

for (const [name, answer] of [
  ['a lost connection', new TypeError('Failed to fetch')],
  ['another server error', [500, 'ZeroDivisionError']],
  ['a lock timeout', [500, 'QueryTimeoutError']],
  ['a refusal', [417, 'ValidationError']],
]) {
  test(`${name} is never sent again, since the save may have gone through`, async () => {
    const sent = respondInTurn(answer, [200]);
    await assert.rejects(insertDocument('Item', {}));
    assert.equal(sent.length, 1);
  });
}

test('a method call is sent again only when it asks for it', async () => {
  let sent = 0;
  globalThis.fetch = async () => {
    sent++;
    return sent % 2
      ? new Response('{"exc_type":"QueryDeadlockError"}', { status: 500 })
      : new Response('{"message":"paid"}');
  };
  assert.equal(await call('pay', {}, { retryRolledBack: true }), 'paid');
  assert.equal(sent, 2);
  await assert.rejects(call('pay'));
  assert.equal(sent, 3);
});
