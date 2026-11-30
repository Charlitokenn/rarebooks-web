import { HiddenMap, ListViewSettings } from 'fyo/model/types';
import { FrappeDoc } from 'src/frappe/document';
import { locationTrackingOn } from 'src/utils/locations';

/** Books Ledger Entry, served by Frappe. Only the server posts and reverts entries. */
export class AccountingLedgerEntry extends FrappeDoc {
  static override doctype = 'Books Ledger Entry';
  static override presentation = {
    label: 'Accounting Ledger Entry',
    nameField: { label: 'Entry No.' },
    quickEditFields: [
      'posting_date',
      'account',
      'party',
      'debit',
      'credit',
      'voucher_type',
      'voucher_no',
      'reverted',
      'reverts',
    ],
  };

  // The shop location shows only while tracking is on (spec 0029 AC-1, AC-20).
  hidden: HiddenMap = {
    location: () => !locationTrackingOn() && !this.location,
  };

  declare location?: string;

  static getListViewSettings(): ListViewSettings {
    return {
      columns: [
        'posting_date',
        'account',
        'party',
        'debit',
        'credit',
        'voucher_no',
      ],
    };
  }
}
