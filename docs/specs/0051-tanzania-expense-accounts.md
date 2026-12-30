# 0051. Tanzanian expense accounts in the chart of accounts

**Date**: 2026-12-30
**Status**: Proposed

## Summary

A company in Tanzania gets four more expense accounts when it finishes the setup wizard: Security, LUKU (prepaid electricity), Garbage Disposal and Business License. A user who picked Swahili sees Ulinzi, LUKU, Takataka and Leseni ya Biashara. LUKU takes the place of Utility Expenses for new shops. Tanzanian shops that already finished setup get the four accounts once, on the next update, and lose nothing.

## Context

Tanzania has no chart of its own in RareBooks, so the setup wizard suggests the standard chart. Its Indirect Expenses group (costs of running the shop, not of the goods sold) has general accounts such as Office Rent and Utility Expenses. It has none for costs nearly every Tanzanian shop pays: a guard, LUKU tokens, garbage collection and the yearly business license. Owners must add these by hand on a desktop, because the Chart of Accounts page is not on the phone, or record them under a vague account.

Account names are records. Setup saves them in English even when it runs in Swahili (spec 0033 AC-12), and /books shows each one in the user's language from `sw.po`, because Books Account is a translated doctype. So one account serves both languages.

Setup already has a step for country records, `ensure_regional_records` in `regional.py`, which only India uses today.

## Requirements

**User stories**:
- As a shop owner in Tanzania, I want the costs I pay every month already in my chart of accounts, so I can record them on day one.
- As a Swahili speaking user, I want those accounts in Swahili, so I pick the right one without guessing.
- As an owner already using RareBooks, I want the same accounts without redoing setup or losing any history.

**Acceptance criteria**:
- **AC-1**: When a company with country Tanzania finishes setup, the chart has Security, LUKU, Garbage Disposal and Business License. Each is a ledger account (one you can post to) directly under Indirect Expenses, with root type Expense and the group's account type (empty in the standard chart).
- **AC-2**: The same setup does not create Utility Expenses. This holds for every chart that has an account of exactly that name (the standard and India charts today).
- **AC-3**: When the chosen chart has no Indirect Expenses group, setup creates it under the chart's first Expense root, then adds the four accounts to it.
- **AC-4**: The accounts are saved under their English names, even when setup runs in Swahili. A Swahili user sees Ulinzi, LUKU, Takataka and Leseni ya Biashara wherever /books shows translated account names. An English user sees the English names.
- **AC-5**: A company in any other country gets exactly the chart it gets today, Utility Expenses included.
- **AC-6**: On update, a site that has finished setup and whose company country is Tanzania gets whichever of the four accounts it lacks. Nothing is removed, renamed or moved: Utility Expenses and its entries stay.
- **AC-7**: The update never fails because of a shop's own chart. An account that already has one of the four names is left as it is, whatever its type or place. If Indirect Expenses is missing, the group is created. If that name is taken by a ledger account or by another root type, the new accounts go directly under the first Expense root. A site with no Expense root is skipped.
- **AC-8**: The update changes nothing on a site in another country or one that has not finished setup. Running it again on an unchanged chart adds nothing.
- **AC-9**: The demo shop still seeds on a new Tanzanian site and on a USD site.

## Options considered

### Option 1: Country records in `regional.py` (chosen)

Filter Utility Expenses out of the loaded chart, then add the four accounts in the country step setup already has.

**Pros**: follows the India pattern, works with whichever chart the owner picks, and the update patch can use the same function.
**Cons**: the Tanzanian accounts live in Python, apart from the chart files.

### Option 2: A full Tanzanian chart file

Copy the standard chart to `tz.json` with the changes, and let the wizard suggest it.

**Pros**: the whole chart is visible in one file, and the owner sees "Tanzania" in the wizard.
**Cons**: about a hundred copied accounts to keep in step with the standard chart. The translation extractor skips account names in country charts. An owner who picks another chart gets none of the four, and existing shops still need separate code.

### Option 3: Add the accounts to the standard chart

**Pros**: the smallest change.
**Cons**: every country on the standard chart would get LUKU, a Tanzanian brand.

## Decision

**Chosen option**: Option 1: country records in `regional.py`.

Setup drops Utility Expenses from the chart and adds the four accounts when the company country is Tanzania, and a one time patch adds the missing ones to shops already set up.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`)

## Rationale

The need depends on the country, not on the chart, and `ensure_regional_records` is already where setup handles that. A chart file would copy a hundred accounts to change five, and would miss the shops already running.

LUKU replaces Utility Expenses because two accounts that both fit electricity would split the same cost in reports. Existing shops keep Utility Expenses, because it may hold entries, and removing an account from a live chart is the owner's choice.

## Feature design

**Data model sketch**: no schema change. Four Books Account rows per Tanzanian company:

| `account_name` (saved) | Swahili in `sw.po` | `parent_books_account` | `root_type` | `account_type` | `is_group` |
|---|---|---|---|---|---|
| Security | Ulinzi | Indirect Expenses | Expense | from the group | 0 |
| LUKU | LUKU | Indirect Expenses | Expense | from the group | 0 |
| Garbage Disposal | Takataka | Indirect Expenses | Expense | from the group | 0 |
| Business License | Leseni ya Biashara | Indirect Expenses | Expense | from the group | 0 |

**API surface**: none. No endpoint is added. `complete_setup` keeps its input and answer.

**How setup runs**:
1. `run_setup` loads the chart, then passes it through a small pure function in `regional.py` that takes the accounts and the country. For Tanzania it leaves out the ledger named exactly "Utility Expenses". For any other country it returns the list unchanged. `load_chart` stays country neutral.
2. `ensure_chart` creates that list, and the rest of setup uses the same list.
3. `ensure_regional_records("Tanzania")` adds the four accounts through one shared function, which the patch calls too.

**The shared function** finds the parent, then creates each missing name:

| State of "Indirect Expenses" | Parent used |
|---|---|
| A group with root type Expense | that group |
| Does not exist | a new group of that name under the first Expense root |
| A ledger, or another root type | the first Expense root itself |
| Missing or unusable, and the site has no Expense root | none, add nothing |

"First Expense root" is the oldest one by `lft` (its place in the tree), the rule `_root_account` in `coa.py` already uses. `_root_account` throws when there is none, so check before calling it.

**Value sourcing**:
| Action | Value produced or displayed | Source |
|---|---|---|
| Setup | Whether the company is Tanzanian | `wizard.country == "Tanzania"` (Frappe's country name) |
| Patch | Whether the company is Tanzanian | `company_country()` in `settings.py` |
| Patch | Whether setup is finished | Books Accounting Settings `setup_complete` |
| Both | The four English names | a constant in `regional.py`, in the order of the table above |
| Both | Parent group | the table above |
| Both | Root type and account type | taken from the parent by `BooksAccount.set_missing_values` |
| /books | Name in the user's language | `sw.po`, through the existing `getLinkLabel` |

**Key invariants**:
- The saved name is always the plain English string, never the result of `_()` or `_lt()`.
- The names must still reach `main.pot`. The chart extractor reads only the chart files, so mark the constants with `N_`, a function that returns its text unchanged. Frappe's extractor already looks for that name (`PYTHON_KEYWORDS` in `frappe/gettext/translate.py`). Define it locally if Frappe has none to import.
- LUKU needs its own Swahili entry "LUKU", because `test_every_books_string_has_swahili` fails on an empty one.
- Utility Expenses is never deleted, only not created.

**Security model**: no change. Setup still needs write access to Books Setup Wizard, and the patch runs inside `bench migrate`.

**Critical test scenarios**:
- Pure function: Tanzania with the standard and India charts leaves out only Utility Expenses; another country gets the same list back. Check the list, not the database, since an earlier test may have created the account. Verifies **AC-2**, **AC-5**
- Setup as Tanzania in Swahili: the four English names exist under Indirect Expenses, and no account has a Swahili name. Verifies **AC-1**, **AC-4**
- Shared function with no Indirect Expenses group: the group and the four accounts are created. Verifies **AC-3**
- Patch: adds only the missing accounts, keeps Utility Expenses, and a second run adds nothing. Verifies **AC-6**, **AC-8**
- Patch with Indirect Expenses as a ledger, with "Security" already an Asset account, and with no Expense root: it finishes without an error. Verifies **AC-7**
- Patch on an Indian site and on a site not set up: no change. Verifies **AC-8**
- Demo expenses resolve to an account that exists, with and without Utility Expenses. Verifies **AC-9**

## Build plan

1. Add the chart filter, the four names and the shared function to `regional.py`, and call them from `run_setup`, with their tests. Update `test_setup_in_swahili_keeps_the_site_and_its_records_in_english`, which runs as Tanzania and expects every standard account. Satisfies **AC-1**, **AC-2**, **AC-3**, **AC-5**
2. Regenerate `main.pot`, confirm all four names are in it, and add the Swahili to `sw.po`. Satisfies **AC-4**
3. Add the patch `frappe_books.patches.add_tanzania_expense_accounts` under `[post_model_sync]` in `patches.txt`, with its tests. Satisfies **AC-6**, **AC-7**, **AC-8**
4. In `demo/shop.py`, post the two "Electricity tokens" expenses to LUKU when it exists, else to Utility Expenses, and test the choice. Satisfies **AC-9**
5. Check on a real site: finish the wizard as Tanzania on a new site, look at the chart and the expense account picker in English and Swahili, then run the patch on a site set up before this change. Satisfies **AC-1**, **AC-2**, **AC-4**, **AC-6**
6. Add a short Tanzania section to `getting-started/chart-of-accounts.mdx` in `rarebooks-site`. Satisfies **AC-1**, **AC-2**

## Migration plan

**Strategy**: add only, in one patch that runs once per site.
**Phases**:
1. Deploy. `bench migrate` adds the missing accounts to Tanzanian shops already set up. New shops get them from setup.
**Rollback**: revert the commit. The added accounts stay and do no harm; an owner can delete any that has no entries.
**Risks**: a shop that made its own account for the same cost, such as "Umeme" or "Ulinzi", sees a near duplicate. It can delete the new one, and the patch does not run again to bring it back.

## Consequences

**Positive**:
- Tanzanian shops can record guard, electricity, garbage and license costs from day one, in either language.
- Another country can get its own accounts the same way.

**Negative / tradeoffs**:
- New Tanzanian shops have no ready account for water or other utility bills. They add one or use Miscellaneous Expenses.
- New and existing Tanzanian shops differ: existing ones have both LUKU and Utility Expenses.
- A foreign chart with several Expense roots, such as Guatemala's, gets the new group under the first, which may be its cost of sales root.
- A shop that renamed Indirect Expenses gets a new group with the old name.

**Neutral**:
- Changing the company country after setup adds nothing, as for India today.
- The four accounts can be renamed or deleted like any other.

## Follow-up

- [ ] Have the native Swahili reviewer (spec 0033 AC-16) check the four names along with the rest of the sheet.
