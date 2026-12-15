import { FrappeDoc } from 'src/frappe/document';
import { withoutCreate } from 'src/frappe/schema';

/**
 * A Books Location User row: a user who sees this location, and whether it is
 * where their new documents start (spec 0029 AC-15). Only Books Managers read
 * and write the table (permission level 1).
 */
export class LocationUser extends FrappeDoc {
  static override presentation = {
    label: 'Location User',
    fields: withoutCreate(['user']),
  };

  /** Staff users, read on the server, since Frappe shows other users only to a System Manager. */
  static override linkQueries = {
    user: 'frappe_books.permissions.search_users',
  };
  declare user?: string;
  declare is_default?: boolean;
}

/** Books Location, served by Frappe. */
export class Location extends FrappeDoc {
  static override doctype = 'Books Location';
  static override presentation = {
    label: 'Location',
    nameField: { label: 'Location Name' },
    quickEditFields: ['address', 'users'],
  };

  static override rowModels = { users: LocationUser };
}
