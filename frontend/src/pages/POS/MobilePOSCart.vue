<template>
  <FrappeBottomSheet
    :open="open"
    :title="t`Cart`"
    @update:open="(value: boolean) => $emit('update:open', value)"
  >
    <div class="flex flex-col px-4">
      <div class="pb-3">
        <MultiLabelLink
          v-if="sinvDoc.fieldMap"
          class="w-full"
          secondary-link="phone"
          :border="true"
          :value="sinvDoc.party"
          :df="sinvDoc.fieldMap.party"
          :show-clear-button="true"
          :read-only="sinvDoc.isSubmitted"
          @change="(party: string) => $emit('setCustomer', party)"
        />
      </div>

      <!-- Rows hold a stepper, so a stretched button under it opens the row. -->
      <FrappeList
        class="-mx-4 list-row-px-4"
        :columns="['minmax(0,1fr)', 'auto']"
      >
        <FrappeListRow
          v-for="row in sinvDoc.items ?? []"
          :key="row.name"
          class="py-2.5"
        >
          <FrappeListCell>
            <button
              type="button"
              class="absolute inset-0"
              :aria-label="row.item"
              :disabled="!!row.is_free_item || sinvDoc.isSubmitted"
              @click="$emit('edit', row)"
            />
            <div class="min-w-0">
              <div class="truncate text-lg text-ink-gray-8">{{ row.item }}</div>
              <div class="mt-0.5 truncate text-md tabular-nums text-ink-gray-5">
                {{ getRowMeta(row) }}
              </div>
              <!-- Above the button that covers the row. -->
              <LineDiscountButton
                class="relative mt-1.5"
                size="md"
                :row="row"
                @click="$emit('edit', row)"
              />
            </div>
          </FrappeListCell>
          <FrappeListCell class="justify-end">
            <NumberStepper
              v-if="!row.is_free_item && !sinvDoc.isSubmitted"
              class="relative w-44"
              removable
              :min="1"
              :value="getCartRowQuantity(row)"
              :df="{
                fieldname: 'quantity',
                fieldtype: 'Float',
                label: t`Quantity of ${row.item ?? ''}`,
              }"
              @change="(quantity: number) => setQuantity(row, quantity)"
              @remove="row.parentdoc?.remove('items', row.idx as number)"
            />
            <span v-else class="text-lg tabular-nums text-ink-gray-7">
              {{ getCartRowQuantity(row) }}
            </span>
          </FrappeListCell>
        </FrappeListRow>
      </FrappeList>

      <div
        v-if="hasAddButton"
        class="-mx-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-outline-gray-1 px-4 pt-3"
      >
        <SaleDiscountButton
          :aria-describedby="blockedReason ? reasonId : undefined"
          @click="$emit('saleDiscount')"
        />
        <p
          v-if="blockedReason"
          :id="reasonId"
          class="text-p-sm text-ink-gray-5"
        >
          {{ blockedReason }}
        </p>
      </div>
      <dl
        class="-mx-4 flex flex-col gap-2 px-4 py-3 text-md tabular-nums"
        :class="hasAddButton ? '' : 'border-t border-outline-gray-1'"
      >
        <div
          v-for="total in totals"
          :key="total.label"
          class="flex items-center justify-between gap-4"
          :class="
            total.strong
              ? 'text-md-semibold text-ink-gray-8'
              : 'text-ink-gray-7'
          "
        >
          <dt>
            <SaleDiscountButton
              v-if="total.isSaleDiscount"
              @click="$emit('saleDiscount')"
            />
            <template v-else>{{ total.label }}</template>
          </dt>
          <dd dir="ltr">{{ fyo.format(total.value, 'Currency') }}</dd>
        </div>
      </dl>

      <DiscountLimitWarning class="pb-1" />
      <MobileSheetFooter>
        <FrappeButton
          v-if="!sinvDoc.isSubmitted"
          class="flex-1"
          size="lg"
          :label="t`Hold`"
          @click="$emit('hold')"
        />
        <FrappeButton
          class="flex-[2]"
          size="lg"
          variant="solid"
          :disabled="disablePay"
          :label="payLabel"
          @click="$emit('pay')"
        />
      </MobileSheetFooter>
    </div>
  </FrappeBottomSheet>
</template>

<script setup lang="ts">
import { t } from 'fyo';
import {
  BottomSheet as FrappeBottomSheet,
  Button as FrappeButton,
} from 'frappe-ui';
import {
  List as FrappeList,
  ListCell as FrappeListCell,
  ListRow as FrappeListRow,
} from 'frappe-ui/list';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import DiscountLimitWarning from 'src/components/POS/DiscountLimitWarning.vue';
import LineDiscountButton from 'src/components/POS/LineDiscountButton.vue';
import SaleDiscountButton from 'src/components/POS/SaleDiscountButton.vue';
import MultiLabelLink from 'src/components/Controls/MultiLabelLink.vue';
import NumberStepper from 'src/components/POS/NumberStepper.vue';
import { POS_ITEM_TOAST_ID } from 'src/components/POS/types';
import { fyo } from 'src/initFyo';
import MobileSheetFooter from 'src/mobile/MobileSheetFooter.vue';
import { showToast } from 'src/utils/interactive';
import { CostLine, getCostLines } from 'src/utils/pos';
import { getCartRowQuantity, setCartQuantity } from 'src/utils/posCart';
import {
  getDiscountLabel,
  getRowDiscount,
  getSaleDiscount,
  getSaleDiscountBlock,
  isRowDiscountOffered,
  isSaleDiscountOffered,
} from 'src/utils/posDiscounts';
import type { POSPermissions } from 'src/utils/posSetup';
import { computed, inject, useId, type Ref } from 'vue';

/** The cart sheet: customer, lines with quantity steppers, totals, Hold and Pay; a submitted sale only pays. */
defineProps<{ open: boolean; disablePay: boolean }>();

defineEmits<{
  'update:open': [open: boolean];
  setCustomer: [party: string];
  edit: [row: SalesInvoiceItem];
  saleDiscount: [];
  hold: [];
  pay: [];
}>();

const sinvDoc = inject('sinvDoc') as Ref<SalesInvoice>;
const permissions = inject('posPermissions') as Ref<POSPermissions>;

const reasonId = useId();
const blockedReason = computed(() => getSaleDiscountBlock(sinvDoc.value));
/** The discount on the sale, whose button stands in for the totals' Discount line. */
const saleDiscount = computed(() =>
  isSaleDiscountOffered(sinvDoc.value, permissions.value)
    ? getSaleDiscount(sinvDoc.value)
    : null
);
const hasAddButton = computed(
  () =>
    !saleDiscount.value &&
    isSaleDiscountOffered(sinvDoc.value, permissions.value)
);

type Total = CostLine & { strong?: boolean; isSaleDiscount?: boolean };
const totals = computed<Total[]>(() => [
  ...getTotalLines(),
  {
    label: t`Grand Total`,
    value: sinvDoc.value.grand_total ?? fyo.pesa(0),
    strong: true,
  },
]);

/** The sale discount's line stays while it is worked out, or comes to nothing, so it can be removed. */
function getTotalLines(): Total[] {
  const [netTotal, ...changes] = getCostLines(sinvDoc.value);
  if (!saleDiscount.value) {
    return [netTotal, ...changes];
  }

  const value = sinvDoc.value.total_discount ?? fyo.pesa(0);
  return [
    netTotal,
    { label: t`Sale discount`, value, isSaleDiscount: true },
    ...changes.filter((line) => line.fieldname !== 'total_discount'),
  ];
}

const payLabel = computed(() => {
  const amount = fyo.format(sinvDoc.value.grand_total ?? 0, 'Currency');
  return sinvDoc.value.isReturn ? t`Refund ${amount}` : t`Pay ${amount}`;
});

function getRowMeta(row: SalesInvoiceItem): string {
  const rate = fyo.format(row.transfer_rate ?? 0, 'Currency');
  // The discount button shows it where there is one.
  const discount = getRowDiscount(row);
  const given =
    discount && !isRowDiscountOffered(row, permissions.value)
      ? getDiscountLabel(discount, sinvDoc.value)
      : '';
  return [rate, row.tax, row.pricing_rule, given].filter(Boolean).join(' · ');
}

async function setQuantity(row: SalesInvoiceItem, quantity: number) {
  try {
    await setCartQuantity(row, quantity);
  } catch (error) {
    showToast({
      id: POS_ITEM_TOAST_ID,
      type: 'error',
      message: t`${error as string}`,
    });
  }
}
</script>
