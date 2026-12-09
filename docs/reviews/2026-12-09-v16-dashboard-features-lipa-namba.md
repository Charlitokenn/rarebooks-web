# Review, v16-dashboard-features (Lipa Namba fallback, specs 0034 and 0035), 2026-12-09

**Reviewed by**: Sonnet 5.5 (author on Sonnet 5.5, fresh context)
**Scope**: 20 changed files plus docs, feature range d6ff44f~1..HEAD (0487adc), not the whole branch
**Verdict**: Changes requested

## Summary
This change adds the Lipa Namba fallback to the Subscription page. Your site keeps a checked copy of the payment image and details that it pulls in the signed `get_state` answer. It shows one panel with a single chat button, and it retires the 0034 report flow. The work is careful and matches nearly every acceptance criterion in spec 0035, and the tests are thorough. The one issue to fix is that a failure while writing the image file can break the whole state pull, which is also the path that unlocks a paid site.

## Major
### 🟠 A file write error in the optional image cache fails the whole state pull, `frappe_books/subscription/lipa_namba.py:143` (and `:174` to `:191`)
**Problem**: `sync()` calls `store_image()` inside `pull_state()`. `store_image()` only returns None for bad content. Any OSError from `os.makedirs`, `tempfile.mkstemp`, the write, `os.chmod` or `os.replace` (disk full, read only or wrong owner `public/files`) is re-raised by the `except BaseException` block. `_pull_and_report` only catches `ControlSiteUnreachable`, so it frees the pull window and re-raises, and the request ends as a 500. Frappe rolls back, so the state that `apply_synced_state` had just applied in the same pull is lost too.
**Why it matters**: The image is a nice to have, but the pull is how a paid or renewed site gets unlocked when a push was missed. While the folder can't be written, every Subscription page open fails, nothing is applied, and the window is freed so each open tries again. AC-9 says a bad image "does not fail the pull", and that intent should cover a write failure, not only bad bytes. I could not run the benches here, so I judged this from reading the code. It needs an unusual host fault to trigger, which is why this is Major and not a Blocker.
**Suggested fix**: In `sync()`, catch `OSError` around `store_image`, treat it like a refused image (keep the old copy, log one error, don't fail the pull). Probably do not store the hash as refused in that case, so the next pull tries again once the disk is fine. Add a test that patches `os.replace` or `mkstemp` to raise and checks that the state still applies.

## Minor
### 🟡 Cleanup can delete another worker's temp file mid write, `frappe_books/subscription/lipa_namba.py:212` to `:220`
**Problem**: `remove_old_files()` removes every `books-lipa-namba-*` file except the current one, and that pattern also matches the `books-lipa-namba-tmp-*` files of a pull that is writing right now in another worker.
**Why it matters**: The other worker's `os.replace` then fails with FileNotFoundError, which hits the Major issue above. It is rare (two pulls and a commit overlapping), but nothing makes it impossible.
**Suggested fix**: Skip temp files unless they are older than a few minutes, or keep the temp file names out of the delete pattern and clean them by age.

### 🟡 The WhatsApp number goes into the URL without encoding, `frappe_books/subscription/lipa_namba.py:98`
**Problem**: `number` is placed straight after `wa.me/`. The customer site stores whatever the signed block holds (any text up to 140 characters).
**Why it matters**: The source is the signed control site, which validates digits, so there is no live risk, and the page does not use the link now. But the link is still built on every call, and it is the first thing that comes back if WhatsApp returns.
**Suggested fix**: Keep digits only, or `quote(number, safe="")`, and drop the link if nothing is left.

## Nits
- ⚪ `frontend/src/pages/Subscription/LipaNambaPanel.vue:177`, the `setTimeout` that resets "Copied" is not cleared on unmount or on a second tap. Harmless, but a stale timer can flip the label early.
- ⚪ `frappe_books/locale/main.pot` and `sw.po`, a re-extract reordered about 800 lines each, so the diff hides the real string changes. Worth keeping to the extractor's stable order next time.
- ⚪ `frappe_books/subscription/__init__.py:6`, the import was reflowed to multiple lines for no change in names.

## Strengths
- The cache path is defensive in the right places: base64 length cap, SHA256 match, signature based extension (never a sent content type), temp file then `os.replace`, a plain file with no File document so the lock never fires, and cleanup only after commit.
- A refused hash is remembered and sent instead of the cached hash, so a bad image is logged once and not re downloaded on every pull. A missing or malformed block changes nothing.
- The fields are written in one place (`state.save_lipa_namba` under `_locked_facts()`), skip the save when nothing changed (no extra Version rows), and run even when the state is not newer.
- The show rule, the instruction line by `locked` then `phase`, the hidden support card (AC-15), and the one full width chat button all follow the spec. The status only refresh keeps the block and still refreshes the line.
- AC-5 is enforced by a test that greps every tracked app file for the numbers, built at runtime so the test itself doesn't hold them.

## Test coverage
Python: `test_subscription_lipa_namba.py` covers the block and its null cases, the PayPal site sending no key, `PaymentUnavailable` versus the final refusals, the first pull, the same hash on the next pull, swap with deletion after commit, rollback keeping the old file, tampered and RIFF but not WebP bytes, a refused hash logged once and cleared by a good hash, new text with the same image, a new hash with no bytes, a malformed block, disabled settings, a state that is not newer, a file deleted by hand, the details by language and without an image or amount, and the retired report method and patch. That is strong against AC-1, 2, 3, 4, 6, 8, 9, 10 and 11.
Frontend: `subscription.test.mjs` covers the show rule, the instruction line, the status only refresh and the save name. `lipa-namba-panel.spec.ts` (Playwright) covers the panel, full screen view, Copy including a refused clipboard, contact buttons and layout. AC-5 has its own test.
Gaps: no test for a file system error during the image write (the Major finding), and none for two overlapping pulls and the cleanup race (Minor). I did not run the suites, and the control site side (AC-7, AC-8 sending, AC-13) is outside this repo and was not reviewed.
