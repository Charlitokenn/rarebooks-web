import { t } from 'fyo';
import { Action } from 'fyo/model/types';
import getCommonExportActions from 'reports/commonExporter';
import { Report } from 'reports/Report';
import { ServerRow } from 'reports/serverReport';
import { ColumnField, PhoneLayout, ReportRow } from 'reports/types';
import { Field, RawValue } from 'schemas/types';
import { getLocationOptions, locationTrackingOn } from 'src/utils/locations';

export class GeneralLedger extends Report {
  // A getter, so the title is translated after the language loads.
  static get title() {
    return t`General Ledger`;
  }
  static reportName = 'general-ledger';
  static serverReportName = 'Books General Ledger';
  static phoneLayout: PhoneLayout = {
    type: 'entries',
    date: 'date',
    title: 'account',
    amount: 'debit',
    credit: 'credit',
    meta: ['reference_name', 'party'],
    balance: 'balance',
    chips: ['location', 'fromDate', 'toDate', 'account', 'party'],
  };
  usePagination = true;

  ascending = false;
  reverted = false;
  /** The doctype of the entries' documents, or `All`. */
  referenceType = 'All';
  groupBy: 'none' | 'party' | 'account' | 'reference_name' = 'none';
  /** One location, "All locations" (empty) or "No location" (spec 0029 AC-12). */
  location?: string;
  locationOptions?: { label: string; value: string }[];

  async setDefaultFilters() {
    if (!this.toDate) {
      const { fromDate, toDate } = await this.getDefaultFilters();
      this.toDate = toDate as string;
      this.fromDate = fromDate as string;
    }

    if (locationTrackingOn()) {
      this.locationOptions ??= await getLocationOptions();
    }
  }

  /** The Location filter, first, while tracking is on (spec 0029 AC-12). */
  getLocationFilters(): Field[] {
    if (!locationTrackingOn() || !this.locationOptions) {
      delete this.location;
      return [];
    }

    return [
      {
        fieldtype: 'Select',
        fieldname: 'location',
        label: t`Location`,
        options: this.locationOptions,
      } as Field,
    ];
  }

  getReportRow(row: ServerRow): ReportRow {
    const reportRow = super.getReportRow(row);
    reportRow.isSummary = row.type !== 'entry';
    for (const cell of reportRow.cells) {
      cell.italics = row.type === 'opening' || row.type === 'total';
      cell.bold = row.type === 'closing';
    }

    return reportRow;
  }

  formatValue(column: ColumnField, rawValue: RawValue | undefined): string {
    if (column.fieldname === 'reverted') {
      return rawValue ? t`Reverted` : '';
    }

    return super.formatValue(column, rawValue);
  }

  getActions(): Action[] {
    return getCommonExportActions(this);
  }

  getFilters() {
    const refTypeOptions = [
      { label: t`All`, value: 'All' },
      { label: t`Sales Invoices`, value: 'Books Sales Invoice' },
      { label: t`Purchase Invoices`, value: 'Books Purchase Invoice' },
      { label: t`Payments`, value: 'Books Payment' },
      { label: t`Journal Entries`, value: 'Books Journal Entry' },
      { label: t`Expenses`, value: 'Books Expense' },
    ];

    if (this.fyo.singles.AccountingSettings?.enable_inventory) {
      refTypeOptions.push(
        { label: t`Shipment`, value: 'Books Shipment' },
        { label: t`Purchase Receipt`, value: 'Books Purchase Receipt' },
        { label: t`Stock Movements`, value: 'Books Stock Movement' }
      );
    }

    return [
      ...this.getLocationFilters(),
      {
        fieldtype: 'Select',
        options: refTypeOptions,
        label: t`Ref Type`,
        fieldname: 'referenceType',
        placeholder: t`Ref Type`,
      },
      {
        fieldtype: 'DynamicLink',
        label: t`Ref Name`,
        references: 'referenceType',
        placeholder: t`Ref Name`,
        emptyMessage: t`Change Ref Type`,
        fieldname: 'referenceName',
      },
      {
        fieldtype: 'Link',
        target: 'Account',
        placeholder: t`Account`,
        label: t`Account`,
        fieldname: 'account',
      },
      {
        fieldtype: 'Link',
        target: 'Party',
        label: t`Party`,
        placeholder: t`Party`,
        fieldname: 'party',
      },
      {
        fieldtype: 'Date',
        placeholder: t`From Date`,
        label: t`From Date`,
        fieldname: 'fromDate',
      },
      {
        fieldtype: 'Date',
        placeholder: t`To Date`,
        label: t`To Date`,
        fieldname: 'toDate',
      },
      {
        fieldtype: 'Select',
        label: t`Group By`,
        fieldname: 'groupBy',
        options: [
          { label: t`None`, value: 'none' },
          { label: t`Party`, value: 'party' },
          { label: t`Account`, value: 'account' },
          { label: t`Reference`, value: 'reference_name' },
        ],
      },
      {
        fieldtype: 'Check',
        label: t`Include Cancelled`,
        fieldname: 'reverted',
      },
      {
        fieldtype: 'Check',
        label: t`Ascending Order`,
        fieldname: 'ascending',
      },
    ] as Field[];
  }
}
