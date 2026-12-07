import { t } from 'fyo';
import { AccountReport } from 'reports/AccountReport';
import { ServerRow } from 'reports/serverReport';
import { PhoneTreeLayout, ReportRow } from 'reports/types';
import { Field } from 'schemas/types';
import { getLocationOptions, locationTrackingOn } from 'src/utils/locations';

export class ProfitAndLoss extends AccountReport {
  // A getter, so the title is translated after the language loads.
  static get title() {
    return t`Profit and Loss`;
  }
  static reportName = 'profit-and-loss';
  static serverReportName = 'Books Profit and Loss';
  static phoneLayout: PhoneTreeLayout = {
    ...AccountReport.phoneLayout,
    chips: ['location', ...(AccountReport.phoneLayout.chips ?? [])],
  };

  /** One location, "All locations" (empty) or "No location" (spec 0029 AC-11). */
  location?: string;
  locationOptions?: { label: string; value: string }[];

  async setDefaultFilters(): Promise<void> {
    await super.setDefaultFilters();
    if (locationTrackingOn()) {
      this.locationOptions ??= await getLocationOptions();
    }
  }

  getFilters(): Field[] {
    const filters = super.getFilters();
    if (!locationTrackingOn() || !this.locationOptions) {
      delete this.location;
      return filters;
    }
    return [
      {
        fieldtype: 'Select',
        fieldname: 'location',
        label: t`Location`,
        options: this.locationOptions,
      } as Field,
      ...filters,
    ];
  }

  /** The profit row is bold, with profits in green and losses in red. */
  getReportRow(row: ServerRow): ReportRow {
    const reportRow = super.getReportRow(row);
    if (!row.bold) {
      return reportRow;
    }

    for (const cell of reportRow.cells) {
      cell.bold = true;
      if (typeof cell.rawValue === 'number' && cell.rawValue !== 0) {
        cell.color = cell.rawValue > 0 ? 'green' : 'red';
      }
    }

    return reportRow;
  }
}
