import { FiltersMap, HiddenMap, RequiredMap } from 'fyo/model/types';
import { FrappeDoc } from 'src/frappe/document';
import { locationTrackingOn } from 'src/utils/locations';

/** A Books Journal Entry Account row. */
export class JournalEntryAccount extends FrappeDoc {
  static override presentation = {
    label: 'Journal Entry Account',
    fields: { account: { groupBy: 'root_type', create: false } },
  };

  declare location?: string | null;

  // Every row has a location while tracking is on, bank and cash rows too (spec 0029 AC-7).
  hidden: HiddenMap = {
    location: () => !locationTrackingOn(),
  };

  // The server fills empty rows from the default chain and refuses one still empty.
  required: RequiredMap = {
    location: () => locationTrackingOn(),
  };

  // The Location column shows only while tracking is on (spec 0029 AC-1, AC-20).
  static override hiddenTableFields(): string[] {
    return locationTrackingOn() ? [] : ['location'];
  }

  static filters: FiltersMap = {
    account: () => [['is_group', '=', 0]],
  };
}
