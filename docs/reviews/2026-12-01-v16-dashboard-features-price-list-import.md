# Review, v16-dashboard-features (price list import, spec 0030), 2026-12-01

**Reviewed by**: Sonnet 5.5 (author: Opus)
**Scope**: 14 files across two repos, branch v16-dashboard-features vs 32f7c86~1 in rarebooks-web (12 files) and f49bad3~1 in rarebooks_control (2 files), including uncommitted test additions
**Verdict**: Approve with nits

## Summary
The change adds Price List to the import types in the wizard and on the site's signed endpoints. It does this with one ordered gate table, a split of the type check into a 400 (unknown type) and a 409 `type_not_offered` (known type, setting off), and a matching Refused path on the control site. I found no bugs and nothing that breaks the spec. I read every acceptance criterion against the code and tests. The remaining points are small: a misleading test name, some repeated file parsing, and a few doc follow ups the spec already lists.

## Minor
### 🟡 Template file is parsed several times per call, `rarebooks-web/frappe_books/subscription/bulk_import.py:556`
**Problem**: `_templates()` reads and parses the whole `import_templates.json` (over 1,000 lines) every time it is called. `_refused_write` now calls `is_known` and then `is_importable`, and each of those parses the file. `valid_rows` and `type_columns` then parse it again. That adds two extra parses to every `preview_import` and `start_import`.
**Why it matters**: It is small work and the endpoints are rate limited, so this will not hurt today. It does grow as types are added.
**Suggested fix**: Cache the parsed templates (for example `functools.cache` on a function keyed by nothing, with the file text as the source), or compute `known_doctypes()` once per call and pass it down. If you cache, keep `_templates_text` patchable for the tests that rely on it.

### 🟡 Test name says the opposite of the spec, `rarebooks_control/rarebooks_control/tests/test_bulk_import.py` (`test_a_type_the_site_no_longer_offers_refuses_the_send_and_spends_the_attempt`)
**Problem**: The test name says the refused send "spends the attempt". Spec 0030 AC-8 says the refused send keeps the claimed attempt and does not spend the number, because the number only counts once the site confirms a start. The test body does check the right thing: after the refusal the attempt is 1, and the resend reuses `import_ref` `<name>-1` after a lookup. Only the name is wrong.
**Why it matters**: Someone reading the test list will take the rule to be the reverse of what the spec says.
**Suggested fix**: Rename it to say the refused send keeps its claimed attempt and the next send reuses the same `import_ref`.
**Outcome**: fixed, renamed to `test_a_type_the_site_no_longer_offers_refuses_the_send_and_keeps_the_attempt`.

## Nits
- ⚪ `rarebooks_control/rarebooks_control/tests/test_bulk_import.py` (`test_no_control_site_code_names_price_list`), the file walk reads every `.py`, `.js`, `.json` and `.html` file under the app. This is fine today. If a fixture or translation file ever contains the words "Price List" it will fail with a path that looks unrelated to this spec. A one line message in the assertion naming AC-7 would help.
- ⚪ `rarebooks-web/docs/specs/0030-price-list-import/index.md:5`, the status is still "In Progress", and the two Follow-up boxes (amend spec 0025 AC-11, add Price List and `type_not_offered` to `frappe_books/subscription/AGENTS.md`) are open. These are the `/sync` items the spec already names. The AGENTS.md line for `bulk_import.py` still describes only the older endpoints.
- ⚪ `rarebooks-web/docs/scope/scope.md`, the "Review it" and "Document it" lines for feature 31 are open, as expected for this step.
- ⚪ `rarebooks_control/rarebooks_control/bulk_import.py` (`send`), the comment points to "AC-8, AC-11 and spec 0030 AC-8", which reads as three references to two things. "spec 0025 AC-8, AC-11 and spec 0030 AC-8" is clearer.
- ⚪ `rarebooks-web/frappe_books/tests/test_subscription_bulk_import.py`, the new custom field and last non empty value tests are uncommitted. They commit and run DDL, so they need to land with the rest of the work and be run once on a real site before merge (verify.md lists only the earlier 35 tests).

## Strengths
- One gate table drives both `known_doctypes()` and `importable_doctypes()`, and a drift test parses the wizard's TypeScript table and compares it to the Python tuple, including each gate. The two lists cannot silently diverge.
- The 400 versus 409 split is checked before `valid_rows`, so a type that is not offered never reaches its columns. The tests check that no Data Import or File row is written, that the body carries no row values, and that unknown types still get 400.
- On the control site `_site_refusal` puts the lock and `type_not_offered` cases in one helper, reuses the existing `reload_columns` string, sends no ops alert, and keeps the claimed attempt so the resend looks it up first. A test shows that another 409 status is still treated as a real error.
- The permission change is the minimum needed (`allow_import` and `import` for System Manager and Books Manager only) and is tested for all four roles plus a real Data Import insert as a Books User.
- Edge cases from the spec each have a test: existing name, duplicate item and unit failing the whole list with the right message, resend of only the failed rows, items with no unit, empty lists, and last non empty wins for the parent fields. The shared CSV case covers rows that are apart in the grid.

## Test coverage
Test signal is configured in both repos, and every acceptance criterion has a test that names it with `covers`.
- AC-1: `test_books_user_cannot_import_price_lists` and the wizard node test.
- AC-2 and AC-9: the node test, the drift test, `import_columns` and the gate helper test.
- AC-3 and AC-4: the end to end import, the custom fields test, the template fixture and the shared CSV case.
- AC-5 and AC-6: the existing name and duplicate tests, including the resend.
- AC-7: the site endpoint tests, the control site stub test and the "no code names Price List" check.
- AC-8: the site 409 test and four control site tests (Check, send, other 409, type gone from the site).
- AC-10: the docs section exists in `rarebooks-site/src/content/docs/masters/price-list.mdx` (not in this diff, so I only confirmed it is there).

I could not run the suites in this review. I did not find new logic without a test.
