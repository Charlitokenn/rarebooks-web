# Review, v16-dashboard-features (online orders in Books), 2026-12-25

**Reviewed by**: Sonnet (author on Opus)
**Scope**: 77 files, commits 7bf5d229 to 50191abb against 33e49178 (scope item 45, spec 0045)
**Verdict**: Changes requested

## Summary
The change gives staff a list and screen for online orders, five actions on the server, an hourly expiry job and two pushes, and it takes the store out of preview. The money and stock path is careful: I found no way to post a sale twice, to leave half a sale behind, or to post a total the buyer did not agree to. The one major problem is the order History: it loses the "Fulfilled", "Cancelled" and "Expired" lines when the person or job that did them works in Kiswahili. I did not run the Python, Node or browser suites. Ruff 0.14.10 check and format pass.

## Major

### 🟠 History drops "Fulfilled", "Cancelled" and "Expired" for Kiswahili users, `frappe_books/store/fulfilment.py:186`
Traced into Frappe 16.65.0. The translating step was run with `format_value` and the three strings from `sw.po`. I did not run a full action on a site.

**Problem**: `_history_texts` compares the status stored in Version with the English words. Frappe does not store the raw value. `get_diff` stores `get_formatted()`, and for a Select field `format_value` returns `_(value)` in the language of whoever is saving. For a user in Kiswahili, Fulfil stores `Imekamilishwa`, Cancel stores `Imeghairiwa`, and the job (in the site language) stores `Muda umeisha`. None of them matches, so no line is added. `cancel_reason` is stored translated in the same way.

**Why it matters**: AC-25 and AC-26 fail for the main language of these shops. The History is the audit trail for money and stock actions. Who fulfilled or cancelled an order, and why, is missing for every reader, English readers included.

**Suggested fix**: Make sure the saved values are the raw English ones, for example by setting `frappe.local.lang` to `en` around the save in `_save` and putting it back after, then translating only when the history is read. Cover both the actions and the job. Add a test where the acting user's language is `sw`. Rows already written translated on a test site will stay hidden.

## Minor

### 🟡 A wrong exchange rate can no longer be corrected by amending, `frappe_books/accounting/invoice.py:462`
Traced, not run. The spec asks for this (AC-22), so this is for the owner to decide.

**Problem**: For any sales or purchase invoice with `amended_from` and the same party, `_populate_currency` replaces the currency and rate on every preview and save with those of the cancelled invoice. The form still lets the user type a rate on the new draft (`CommonForm.vue`, `ExchangeRate` is only disabled once submitted). The typed rate is then put back.

**Why it matters**: Cancel and amend is the usual way to fix a wrong rate. This now affects ordinary invoices that have nothing to do with online orders, and the only way out is a new invoice.

**Suggested fix**: For an amendment, keep the source's rate only when the draft has none (the copy already carries it), so a typed rate wins. Returns can stay locked to the original. Amend AC-22 to match.

## Nits
- ⚪ `fulfilment.py:458`, fulfil locks items and then the number series, while an ordinary submit takes the invoice series and then the items. The two can deadlock. Fulfil has written nothing at that point, so InnoDB should pick it and the single retry should cover it (traced, not run).
- ⚪ `notifications/online_orders.py:117`, the payment push does not check who may read the order, so a Manager limited to another location gets the number and total of an order they cannot open. AC-19 does not ask for the check (traced).
- ⚪ `CancelOrdersDialog.vue:93`, after a lost answer the list is not read again and "Cancel orders" stays usable. AC-15 asks for a fresh read first. A second try is harmless, since the server skips cancelled orders (traced).
- ⚪ `frappe_books/store/AGENTS.md:5` and `:62`, and `frontend/AGENTS.md:18`, still describe `books_store_preview`, `preview_on` and `storePreviewOn`, which are gone. The spec lists this for `/sync`.
- ⚪ `CHANGELOG.md` has no entry for online orders or for stores going live, and older entries still say the store shows only with the flag on. Shops with the store switched on become public with this update.

## Strengths
- Every action takes its locks first in a fresh transaction, checks the state under the lock, and saves invoice, shipment, payment and order in one commit. The unique `online_order` link backs that up.
- The `from_online_order` mark is a document flag, which a request cannot set (`flags` is a reserved key in Frappe), and `validate` refuses the link without it.
- The total is checked after submit and before commit, so a changed tax leaves nothing behind.
- A rollback clears queued callbacks, so a retried action does not push twice.
- The expiry job locks and reads each order again before it changes it, and one failure does not stop the rest.
- The concurrency and rights tests use real parallel requests and compare what was left in the database.

## Test coverage
Broad. The Python tests cover double fulfil, fulfil against cancel, a counter sale at the same moment, the retry, a failing payment, stale screens, roles, location limits, the locked site, expiry and bulk cancel. The gap is language. The History tests run in English only. The Kiswahili browser test fulfils an order but asserts only the "marked as paid" line, which comes from a check box and not from a translated Select, so it passes while "Fulfilled" is missing.
