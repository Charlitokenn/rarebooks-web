import { Fyo } from 'fyo';
import { DocValue } from 'fyo/core/types';
import {
  Action,
  FiltersMap,
  HiddenMap,
  ColumnConfig,
  ListViewSettings,
  ValidationMap,
} from 'fyo/model/types';
import { ValidationError } from 'fyo/utils/errors';
import { getMappedDocAction } from 'models/helpers';
import { isHsnCodeHidden } from 'models/regionalModels/in/hsnCode';
import { ModelNameEnum } from 'models/types';
import { Money } from 'pesa';
import { FrappeDoc } from 'src/frappe/document';
import { getField } from 'src/frappe/registry';
import { storePreviewOn } from 'src/utils/onlineStore';
import { call } from 'src/web/api';
import { getFrappeRows } from 'src/frappe/list';
import { AccountRootTypeEnum } from '../Account/types';
import { UOMConversionItem } from './UOMConversionItem';

/**
 * Books Item, served by Frappe. The DocType owns its fields, defaults and
 * rules; its `preview` fills accounts and fetched values while the user edits.
 */
export class Item extends FrappeDoc {
  static override doctype = 'Books Item';
  static override presentation = {
    label: 'Item',
    nameField: { label: 'Item Name', placeholder: 'Item Name' },
    // The server owns these: the low stock mark (spec 0026 AC-6) and the
    // store's public image copy (spec 0040 AC-9).
    omitFields: ['low_stock_notified', 'store_image'],
    quickEditFields: [
      'rate',
      'unit',
      'item_type',
      'item_usage',
      'tax',
      'description',
      'income_account',
      'expense_account',
      'barcode',
      'hsn_code',
      'track_item',
    ],
  };
  static override rowModels = { uom_conversions: UOMConversionItem };
  static override previewMethod = 'preview';

  // The server checks these too; mirrored to show the message at the field.
  validations: ValidationMap = {
    barcode: (value: DocValue) => {
      if (value && !(value as string).match(/^\d{12}$/)) {
        throw new ValidationError(
          this.fyo.t`Barcode must be exactly 12 digits.`
        );
      }
    },
    rate: (value: DocValue) => {
      if ((value as Money).isNegative()) {
        throw new ValidationError(this.fyo.t`Rate can't be negative.`);
      }
    },
    hsn_code: (value: DocValue) => {
      if (isHsnCodeHidden(this.fyo)) {
        return;
      }

      if (value && !(value as string).match(/^\d{4,8}$/)) {
        throw new ValidationError(this.fyo.t`Invalid HSN Code.`);
      }
    },
  };

  // Fields of features turned off in the settings. The DocType's depends_on hides the rest.
  hidden: HiddenMap = {
    hsn_code: () => isHsnCodeHidden(this.fyo),
    track_item: () => !this.fyo.singles.AccountingSettings?.enable_inventory,
    barcode: () => !this.fyo.singles.InventorySettings?.enable_barcodes,
    has_batch: () => !this.fyo.singles.InventorySettings?.enable_batches,
    has_serial_number: () =>
      !this.fyo.singles.InventorySettings?.enable_serial_number,
    uom_conversions: () =>
      !this.fyo.singles.InventorySettings?.enable_uom_conversions,
    item_group: () => !this.fyo.singles.AccountingSettings?.enableitem_group,
    show_in_store: () => !storePreviewOn(),
    store_description: () => !storePreviewOn(),
  };

  static filters: FiltersMap = {
    income_account: () => [
      ['is_group', '=', 0],
      ['root_type', '=', AccountRootTypeEnum.Income],
    ],
    expense_account: (doc) => [
      ['is_group', '=', 0],
      [
        'root_type',
        '=',
        doc.track_item
          ? AccountRootTypeEnum.Liability
          : AccountRootTypeEnum.Expense,
      ],
    ],
  };

  static getActions(fyo: Fyo): Action[] {
    return [
      getMappedDocAction(fyo, {
        group: fyo.t`Create`,
        label: fyo.t`Sales Invoice`,
        condition: (doc) => !doc.notInserted && doc.item_usage !== 'Purchases',
        target: () => [ModelNameEnum.SalesInvoice, 'make_sales_invoice'],
      }),
      getMappedDocAction(fyo, {
        group: fyo.t`Create`,
        label: fyo.t`Purchase Invoice`,
        condition: (doc) => !doc.notInserted && doc.item_usage !== 'Sales',
        target: () => [ModelNameEnum.PurchaseInvoice, 'make_purchase_invoice'],
      }),
    ];
  }

  static getListViewSettings(fyo: Fyo): ListViewSettings {
    return {
      columns: [
        'name',
        'unit',
        'tax',
        'rate',
        // Frappe strips the level 1 field from other roles' reads (spec 0040 AC-6).
        ...(Item.canReadPublished() ? [getPublishedColumn(fyo)] : []),
      ],
    };
  }

  /** Whether the user's roles read the level 1 `show_in_store` field. */
  static canReadPublished(): boolean {
    const field = getField(ModelNameEnum.Item, 'show_in_store');
    return storePreviewOn() && !!field && !field.hidden;
  }

  /** Whether the user's roles may publish items; the server checks again (spec 0040 AC-8). */
  static canPublish(): boolean {
    const field = getField(ModelNameEnum.Item, 'show_in_store');
    return storePreviewOn() && !!field && !field.hidden && !field.readOnly;
  }

  /**
   * Publishes or removes `names` on the online store, skipping the ones the
   * server refuses (AC-8). Sent in batches, each saved on its own, so a large
   * selection with big pictures never runs past the web request's time limit.
   * A batch that fails ends it, with what the earlier ones did still counted.
   */
  static async setPublished(
    names: string[],
    publish: boolean
  ): Promise<PublishResult> {
    const total: PublishResult = { changed: 0, skipped: [] };
    for (let start = 0; start < names.length; start += PUBLISH_BATCH) {
      try {
        const { changed, skipped } = await call<PublishResult>(
          'frappe_books.store.items.set_published',
          { items: names.slice(start, start + PUBLISH_BATCH), publish }
        );
        total.changed += changed;
        total.skipped.push(...skipped);
      } catch (error) {
        return { ...total, error };
      }
    }
    return total;
  }

  /** The documents that take all the items; the server refuses one kept for the other side. */
  static async getInvoiceSchemaNames(
    fyo: Fyo,
    names: string[]
  ): Promise<string[]> {
    const rows = await getFrappeRows(fyo, ModelNameEnum.Item, names, [
      'item_usage',
    ]);
    const usages = rows.map(({ item_usage }) => item_usage);
    const sales = [ModelNameEnum.SalesQuote, ModelNameEnum.SalesInvoice];
    return [
      ...(usages.includes('Purchases') ? [] : sales),
      ...(usages.includes('Sales') ? [] : [ModelNameEnum.PurchaseInvoice]),
    ];
  }
}

const PUBLISH_BATCH = 50;

/** The count changed, why each other item was skipped, and what stopped it early, if anything. */
export interface PublishResult {
  changed: number;
  skipped: { item: string; reason: string }[];
  error?: unknown;
}

function getPublishedColumn(fyo: Fyo): ColumnConfig {
  return {
    label: fyo.t`Published`,
    fieldname: 'show_in_store',
    fieldtype: 'Check',
    badge: (doc) =>
      doc.show_in_store
        ? { label: fyo.t`Published`, theme: 'green' }
        : { label: fyo.t`Not published`, theme: 'gray' },
  };
}
