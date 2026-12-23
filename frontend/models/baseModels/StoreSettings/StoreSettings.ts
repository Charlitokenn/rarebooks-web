import type { HiddenMap } from 'fyo/model/types';
import { runDocMethod } from 'src/frappe/api';
import { FrappeDoc } from 'src/frappe/document';

// What the server fills for a store never saved (AC-11).
const PREFILLED_FIELDS = ['store_name', 'logo', 'privacy_policy'] as const;

// Swatches dark enough for white text, the server's contrast rule (AC-10);
// the picker's own defaults are light. A custom hex is still allowed.
const BRAND_COLORS = [
  { label: 'Slate', value: '#1f2937' },
  { label: 'Red', value: '#b91c1c' },
  { label: 'Orange', value: '#c2410c' },
  { label: 'Amber', value: '#a16207' },
  { label: 'Green', value: '#15803d' },
  { label: 'Teal', value: '#0f766e' },
  { label: 'Blue', value: '#1d4ed8' },
  { label: 'Indigo', value: '#4338ca' },
  { label: 'Purple', value: '#7e22ce' },
  { label: 'Pink', value: '#be185d' },
  { label: 'Black', value: '#000000' },
];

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
      brand_color: { options: BRAND_COLORS },
    },
  };
  static override rowModels = {
    payment_options: StorePaymentOption,
    pickup_points: StorePickupPoint,
  };

  declare store_enabled?: boolean;
  declare store_name?: string;
  declare store_tagline?: string;
  declare logo?: string;
  declare banner?: string;
  declare brand_color?: string;
  declare offer_delivery?: boolean;
  declare delivery_location?: string;
  declare offer_pickup?: boolean;
  declare pickup_points?: StorePickupPoint[];
  declare hold_hours?: number;
  declare payment_options?: StorePaymentOption[];
  declare pay_on_delivery?: boolean;
  declare pay_on_delivery_method?: string;
  declare whatsapp_number?: string;
  declare privacy_policy?: string;

  /**
   * Until the first save, the screen starts from the shop's Print Settings
   * name and logo and a privacy text in the site's language, each only where
   * the field is empty (AC-11). The server knows whether it was ever saved
   * and fills nothing after that. Not a `previewMethod`: that would refill a
   * value the Manager cleared.
   */
  override async afterOpen() {
    if (!this.canEdit) {
      return;
    }

    const edits = this._edits;
    const filled = await runDocMethod(
      'preview',
      this.getMethodDocument(),
      undefined,
      {
        quiet: true,
      }
    );
    // The Manager started typing meanwhile; their values win.
    if (edits !== this._edits) {
      return;
    }

    for (const fieldname of PREFILLED_FIELDS) {
      const value = filled[fieldname] as string | undefined;
      if (value && !this[fieldname]) {
        await this.set(fieldname, value);
      }
    }
  }

  // With inventory off no location holds stock, so none is asked for (AC-3).
  hidden: HiddenMap = {
    delivery_location: () => !inventoryOn(this),
  };
}
