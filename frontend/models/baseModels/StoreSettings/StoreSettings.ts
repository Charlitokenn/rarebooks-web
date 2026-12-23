import type { HiddenMap } from 'fyo/model/types';
import { FrappeDoc } from 'src/frappe/document';

/** Stock is tracked, so delivery and pickup name the location that holds it (spec 0040 AC-17). */
function inventoryOn(doc: FrappeDoc): boolean {
  return !!doc.fyo.singles.AccountingSettings?.enable_inventory;
}

/** A way buyers pay, and the payment method staff record it under (spec 0040 AC-13). */
export class StorePaymentOption extends FrappeDoc {
  static override presentation = {
    label: 'Payment Option',
    fields: { payment_method: { create: false } },
  };

  declare label?: string;
  declare instructions?: string;
  declare payment_method?: string;
  declare enabled?: boolean;
}

/** A place buyers collect orders, and the location its stock comes from (spec 0040 AC-23). */
export class StorePickupPoint extends FrappeDoc {
  static override presentation = {
    label: 'Pickup Point',
    fields: { location: { create: false } },
  };

  declare label?: string;
  declare address?: string;
  declare opening_hours?: string;
  declare location?: string;
  declare enabled?: boolean;

  hidden: HiddenMap = {
    location: () => !inventoryOn(this),
  };
}

/**
 * Books Store Settings, served by Frappe: the shop's public online store,
 * shown on its own Online Store screen (spec 0040). Only Books Manager and
 * System Manager read it; the server checks the turn on rules.
 */
export class StoreSettings extends FrappeDoc {
  static override doctype = 'Books Store Settings';
  static override presentation = {
    label: 'Online Store',
    // Set by the server on the first save (AC-11).
    omitFields: ['prefilled'],
    fields: {
      payment_options: { edit: true },
      pickup_points: { edit: true },
      delivery_location: { create: false },
      pay_on_delivery_method: { create: false },
    },
  };
  static override rowModels = {
    payment_options: StorePaymentOption,
    pickup_points: StorePickupPoint,
  };

  declare store_enabled?: boolean;
  declare store_name?: string;
  declare offer_delivery?: boolean;
  declare delivery_location?: string;
  declare offer_pickup?: boolean;
  declare pickup_points?: StorePickupPoint[];
  declare hold_hours?: number;
  declare payment_options?: StorePaymentOption[];
  declare pay_on_delivery?: boolean;
  declare pay_on_delivery_method?: string;
  declare whatsapp_number?: string;

  // With inventory off no location holds stock, so none is asked for (AC-3).
  hidden: HiddenMap = {
    delivery_location: () => !inventoryOn(this),
  };
}
