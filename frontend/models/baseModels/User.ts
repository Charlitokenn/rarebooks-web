import { FrappeDoc } from 'src/frappe/document';

/**
 * Frappe's User, only so a Users table can pick one (spec 0028 POS profiles,
 * spec 0029 locations). Users are made in Frappe, never from /books, so links
 * to it offer no Create.
 */
export class User extends FrappeDoc {
  static override doctype = 'User';
  static override presentation = { label: 'User' };
}
