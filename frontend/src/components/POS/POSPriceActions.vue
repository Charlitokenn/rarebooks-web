<template>
  <div
    v-if="showCoupon || showLoyalty || showPriceList || showSaleDiscount"
    class="flex flex-wrap items-center gap-1.5"
  >
    <SaleDiscountButton
      class="max-w-full"
      :aria-describedby="blockedReason ? reasonId : undefined"
      @click="$emit('openSaleDiscount')"
    />
    <FrappeButton
      v-if="showCoupon"
      icon-left="lucide-ticket-percent"
      :label="couponLabel"
      @click="$emit('openCouponCode')"
    />
    <FrappeButton
      v-if="showLoyalty"
      icon-left="lucide-gift"
      :label="loyaltyLabel"
      @click="$emit('openLoyaltyProgram')"
    />
    <FrappeButton
      v-if="showPriceList"
      class="max-w-full"
      icon-left="lucide-list-checks"
      :label="sinvDoc.price_list || t`Price list`"
      @click="$emit('openPriceList')"
    />
    <p
      v-if="showSaleDiscount && blockedReason"
      :id="reasonId"
      class="w-full text-sm text-ink-gray-5"
    >
      {{ blockedReason }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import {
  getSaleDiscountBlock,
  isCouponOffered,
  isLoyaltyOffered,
  isPriceListOffered,
  isSaleDiscountOffered,
} from 'src/utils/posDiscounts';
import type { POSPermissions } from 'src/utils/posSetup';
import { computed, inject, useId, type Ref } from 'vue';
import SaleDiscountButton from './SaleDiscountButton.vue';

/** Sale discount, coupon, loyalty and price list actions, each shown when the POS offers it on the sale. */
const props = defineProps<{ appliedCouponsCount?: number }>();
defineEmits<{
  openCouponCode: [];
  openLoyaltyProgram: [];
  openPriceList: [];
  openSaleDiscount: [];
}>();

const sinvDoc = inject('sinvDoc') as Ref<SalesInvoice>;

const showCoupon = computed(() => isCouponOffered(sinvDoc.value));
const showLoyalty = computed(() => isLoyaltyOffered(sinvDoc.value));
const permissions = inject('posPermissions') as Ref<POSPermissions>;
const reasonId = useId();
const showSaleDiscount = computed(() =>
  isSaleDiscountOffered(sinvDoc.value, permissions.value)
);
const blockedReason = computed(() => getSaleDiscountBlock(sinvDoc.value));
const showPriceList = computed(() => isPriceListOffered(sinvDoc.value));

const couponLabel = computed(() => {
  const count = props.appliedCouponsCount ?? 0;
  if (!count) return t`Coupon`;
  return count === 1 ? t`1 coupon applied` : t`${count} coupons applied`;
});
const loyaltyLabel = computed(() => {
  const points = sinvDoc.value.loyalty_points ?? 0;
  return points ? t`${points} points redeemed` : t`Loyalty`;
});
</script>
