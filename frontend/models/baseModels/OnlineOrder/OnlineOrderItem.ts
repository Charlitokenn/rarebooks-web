import { FrappeDoc } from 'src/frappe/document';

/** A Books Online Order Item row, as the buyer agreed to it. */
export class OnlineOrderItem extends FrappeDoc {
  static override presentation = { label: 'Online Order Item' };
}
