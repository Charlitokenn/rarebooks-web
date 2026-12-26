import { DocValue } from 'fyo/core/types';
import type { HiddenMap, ValidationMap } from 'fyo/model/types';
import { ValidationError } from 'fyo/utils/errors';
import { t } from 'fyo/utils/translation';
import { runDocMethod } from 'src/frappe/api';
import { FrappeDoc } from 'src/frappe/document';
import { validateEmail } from 'src/frappe/validation';
import { fyo } from 'src/initFyo';
import { track } from 'src/utils/analytics';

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

/**
 * Mirrors of the server's contact checks (AC-14), so a bad value gets its
 * message at the field. They accept what the server tidies: spaces, dashes,
 * brackets and a leading plus in a number, `http://` and capitals in a link.
 */
function validateWhatsapp(value: DocValue) {
  const digits = String(value ?? '')
    .replace(/[\s\-()]/g, '')
    .replace(/^\+/, '');
  if (digits && !/^[1-9][0-9]{7,14}$/.test(digits)) {
    throw new ValidationError(
      t`Enter the number with its country code, for example 255712345678.`
    );
  }
}

function validateSingleEmail(value: DocValue) {
  // Frappe's check also takes a list, or a name with `<address>`.
  if (/[,<>]/.test(String(value ?? ''))) {
    throw new ValidationError(
      t`Enter one email address, for example shop@example.com.`
    );
  }
  validateEmail(value);
}

function socialValidation(site: string) {
  return (value: DocValue) => {
    let text = String(value ?? '').trim();
    if (!text) {
      return;
    }
    if (!text.includes('://')) {
      text = `https://${text}`;
    }
    const match = /^(https?):\/\/([^/?#]*)([^?#]*)/i.exec(text);
    const host = match?.[2].toLowerCase();
    const path = match?.[3].replace(/\//g, '');
    if (!match || (host !== site && host !== `www.${site}`) || !path) {
      throw new ValidationError(
        t`Enter a link to your page on ${site}, like https://${site}/yourshop.`
      );
    }
  };
}

/**
 * Mirrors of the server's `store/ads.py` (spec 0046 AC-2): a pixel's id, or
 * the network's whole code with one id in it.
 */
const AD_PIXELS = {
  tiktok_pixel_id: {
    plain: /^(?=[0-9]*[A-Za-z])[A-Za-z0-9]{10,40}$/,
    snippets: [/ttq\s*\.\s*load\s*\(\s*(['"])(?<id>[^'"]*)\1/g],
  },
  meta_pixel_id: {
    plain: /^[0-9]{10,20}$/,
    snippets: [
      /fbq\s*\(\s*(['"])init\1\s*,\s*(['"])(?<id>[^'"]*)\2/g,
      /facebook\.com\/tr\?id=(?<id>[^&'"\s<>]*)/g,
    ],
  },
};

function validateAdPixel(
  fieldname: keyof typeof AD_PIXELS,
  label: () => string
) {
  const { plain, snippets } = AD_PIXELS[fieldname];
  return (value: DocValue) => {
    const pasted = String(value ?? '').trim();
    if (!pasted || plain.test(pasted)) {
      return;
    }
    const found = new Set(
      snippets.flatMap((snippet) =>
        [...pasted.matchAll(snippet)].map((match) => match.groups?.id ?? '')
      )
    );
    if (found.size !== 1 || !plain.test([...found][0])) {
      throw new ValidationError(
        t`We couldn't find a pixel ID in ${label()}. Copy the ID from Events Manager in your ad account.`
      );
    }
  };
}

/** Stock is tracked, so delivery and pickup name the location that holds it (spec 0040 AC-17). */
function inventoryOn(): boolean {
  return !!fyo.singles.AccountingSettings?.enable_inventory;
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
    // The row editor shows only the table's columns unless told, and the
    // opening hours are not a column (AC-23).
    quickEditFields: [
      'label',
      'address',
      'opening_hours',
      'location',
      'enabled',
    ],
    fields: { location: { create: false } },
  };

  declare label?: string;
  declare address?: string;
  declare opening_hours?: string;
  declare location?: string;
  declare enabled?: boolean;

  hidden: HiddenMap = {
    location: () => !inventoryOn(),
  };

  // The table's Location column goes with it (spec 0040 AC-3, AC-23).
  static override hiddenTableFields(): string[] {
    return inventoryOn() ? [] : ['location'];
  }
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
    omitFields: [
      'prefilled',
      'share_image',
      'share_source',
      'share_width',
      'share_height',
      'logo_small',
      'logo_source',
      'banner_small',
      'banner_large',
      'banner_source',
      'banner_width',
      'banner_height',
    ],
    fields: {
      payment_options: { edit: true },
      pickup_points: { edit: true },
      delivery_location: { create: false },
      pay_on_delivery_method: { create: false },
      brand_color: { options: BRAND_COLORS },
      price_list: { create: false },
      delivery_fee_item: { create: false },
      // Worked out by the server on every read, never saved (AC-19).
      store_url: { url: true },
    },
  };
  static override rowModels = {
    payment_options: StorePaymentOption,
    pickup_points: StorePickupPoint,
  };

  declare store_enabled?: boolean;
  declare store_url?: string;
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
  declare price_list?: string;
  declare delivery_fee?: unknown;
  declare delivery_fee_item?: string;
  declare whatsapp_number?: string;
  declare phone?: string;
  declare email?: string;
  declare contact_address?: string;
  declare instagram_url?: string;
  declare tiktok_url?: string;
  declare facebook_url?: string;
  declare delivery_policy?: string;
  declare return_policy?: string;
  declare privacy_policy?: string;
  declare tiktok_pixel_id?: string;
  declare meta_pixel_id?: string;
  declare usd_rate?: number;

  validations: ValidationMap = {
    whatsapp_number: validateWhatsapp,
    email: validateSingleEmail,
    instagram_url: socialValidation('instagram.com'),
    tiktok_url: socialValidation('tiktok.com'),
    facebook_url: socialValidation('facebook.com'),
    tiktok_pixel_id: validateAdPixel(
      'tiktok_pixel_id',
      () => t`TikTok Pixel ID`
    ),
    meta_pixel_id: validateAdPixel('meta_pixel_id', () => t`Meta Pixel ID`),
  };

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

    const filled = await runDocMethod(
      'preview',
      this.getMethodDocument(),
      undefined,
      {
        quiet: true,
      }
    );
    // A field the Manager filled meanwhile keeps their value.
    for (const fieldname of PREFILLED_FIELDS) {
      const value = filled[fieldname] as string | undefined;
      if (value && !this[fieldname]) {
        await this.set(fieldname, value);
      }
    }
  }

  /**
   * Counts the store being turned on or off, only once this user's own save
   * went through and changed it (AC-20). A stale copy never gets here: the
   * server refuses it, so another user's change is not counted as this one's.
   */
  override async _sync(): Promise<FrappeDoc> {
    const wasEnabled = !!this._savedValues.store_enabled;
    const doc = await super._sync();
    const isEnabled = !!this._savedValues.store_enabled;
    if (isEnabled !== wasEnabled) {
      track(isEnabled ? 'store_enabled' : 'store_disabled');
    }
    return doc;
  }

  // With inventory off no location holds stock, so none is asked for (AC-3).
  hidden: HiddenMap = {
    delivery_location: () => !inventoryOn(),
    // The store shows item rates while price lists are off (AC-16).
    price_list: () => !this.fyo.singles.AccountingSettings?.enable_price_list,
    // A shop that sells in dollars needs no rate (spec 0046 AC-3).
    usd_rate: () => this.fyo.singles.SystemSettings?.currency === 'USD',
  };
}
