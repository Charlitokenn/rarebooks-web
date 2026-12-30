<template>
  <div ref="root" class="flex flex-col gap-4">
    <FrappeTabButtons
      v-if="!onlyRemove"
      fluid
      :size="isMobile ? 'md' : 'sm'"
      :aria-label="t`Discount type`"
      :model-value="type"
      :options="typeOptions"
      @update:model-value="(value) => setType(value as DiscountType)"
    />

    <!-- Only the field: Enter on a button must still press it. -->
    <div
      v-if="!onlyRemove"
      class="flex flex-col gap-1.5"
      @keydown.enter.prevent="commit"
    >
      <component
        :is="type === 'Percent' ? Float : Currency"
        :key="type"
        ref="field"
        :df="df"
        :value="fieldValue"
        :show-label="true"
        :border="true"
        :required="false"
        :read-only="false"
        :invalid="!!error"
        @change="applyTyped"
      />
      <FrappeErrorMessage :message="error" />
      <p v-if="note && !error" class="text-p-sm text-ink-gray-5">
        {{ note }}
      </p>
    </div>

    <div
      v-if="type === 'Percent' && !onlyRemove"
      role="group"
      class="flex flex-wrap gap-1.5"
      :aria-label="t`Quick discounts`"
    >
      <FrappeButton
        v-for="percent in [0, ...quickPercents]"
        :key="percent"
        class="min-w-fit flex-1 !px-2"
        :size="isMobile ? 'lg' : 'md'"
        :variant="percent === givenPercent ? 'subtle' : 'outline'"
        :aria-pressed="percent === givenPercent"
        :label="percent ? t`${percent}%` : t`None`"
        @click="pick(percent)"
      />
    </div>

    <dl class="flex flex-col gap-2 text-base tabular-nums">
      <div
        v-for="line in lines"
        :key="line.label"
        class="flex justify-between gap-4"
        :class="
          line.strong ? 'text-md-semibold text-ink-gray-8' : 'text-ink-gray-7'
        "
      >
        <dt>{{ line.label }}</dt>
        <dd dir="ltr" :class="line.isDiscount ? 'text-ink-green-5' : ''">
          {{ formatSaleMoney(line.value, sale) }}
        </dd>
      </div>
    </dl>

    <FrappeButton
      v-if="discount"
      theme="red"
      variant="ghost"
      class="self-start"
      icon-left="lucide-x"
      :size="isMobile ? 'lg' : 'sm'"
      :label="t`Remove discount`"
      @click="give(null)"
    />
  </div>
</template>

<script setup lang="ts">
import {
  Button as FrappeButton,
  ErrorMessage as FrappeErrorMessage,
  TabButtons as FrappeTabButtons,
} from 'frappe-ui';
import { t } from 'fyo';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import { Money } from 'pesa';
import type { Field } from 'schemas/types';
import Currency from 'src/components/Controls/Currency.vue';
import Float from 'src/components/Controls/Float.vue';
import { fyo } from 'src/initFyo';
import type { CostLine } from 'src/utils/pos';
import {
  type DiscountLimits,
  formatSaleMoney,
  getDiscountError,
  getDiscountNote,
  getQuickPercents,
} from 'src/utils/posDiscounts';
import type { POSPermissions } from 'src/utils/posSetup';
import { isMobile } from 'src/utils/viewport';
import {
  computed,
  inject,
  nextTick,
  onMounted,
  ref,
  shallowRef,
  watch,
  type Ref,
} from 'vue';
import type { Discount, DiscountType } from './types';

/** Gives, changes or removes one discount, of a cart line or the whole sale (spec 0050 AC-2). */
const props = defineProps<{
  discount: Discount | null;
  /** What the discount comes off. */
  base: Money;
  /** What the maximum amount leaves for it, or null without one. */
  left: Money | null;
  /** What it takes off now. */
  taken?: Money;
  /** Says what an amount comes off, such as the whole line. */
  amountLabel: string;
  /** What the server makes of the discount. */
  lines: (CostLine & { strong?: boolean })[];
  /** Offers nothing but taking the discount off, when no other can be given. */
  onlyRemove?: boolean;
}>();
const emit = defineEmits<{ change: [discount: Discount | null] }>();

const permissions = inject('posPermissions') as Ref<POSPermissions>;
const sale = inject('sinvDoc') as Ref<SalesInvoice>;
const limits = computed<DiscountLimits>(() => ({
  base: props.base,
  maximum: permissions.value.maxDiscountPercent,
  left: props.left,
  given: props.taken ?? fyo.pesa(0),
}));
const note = computed(() => getDiscountNote(limits.value, sale.value));
const quickPercents = computed(() =>
  getQuickPercents(limits.value, sale.value)
);

const root = ref<HTMLElement>();
const field = ref<{ focus: () => void }>();
const type = ref<DiscountType>(props.discount?.type ?? 'Percent');
/** A typed value that can't be given; it stays in the field under its message. */
const refused = shallowRef<number | Money | null>(null);
const error = ref('');

const typeOptions = computed(() => [
  { value: 'Percent', label: t`%` },
  { value: 'Amount', label: t`Amount` },
]);
const df = computed<Field>(() =>
  type.value === 'Percent'
    ? { fieldname: 'discountPercent', fieldtype: 'Float', label: t`Discount %` }
    : {
        fieldname: 'discountAmount',
        fieldtype: 'Currency',
        label: props.amountLabel,
      }
);
const given = computed(() =>
  props.discount?.type === type.value ? props.discount.value : null
);
const givenPercent = computed(() => (props.discount ? given.value : 0));
const fieldValue = computed(() => refused.value ?? given.value ?? undefined);

watch(
  () => props.discount?.type,
  (givenType) => givenType && setType(givenType)
);

onMounted(async () => {
  // A phone's keyboard would cover the sheet's quick picks.
  if (!isMobile.value) {
    await nextTick();
    field.value?.focus();
  }
});

/** Switching changes nothing until a value is entered (spec 0050 AC-3). */
function setType(value: DiscountType) {
  type.value = value;
  clearRefused();
}

function applyTyped(value: number | Money | null) {
  const typed = toDiscount(value);
  error.value = typed ? getDiscountError(typed, limits.value, sale.value) : '';
  if (error.value) {
    refused.value = value;
    return;
  }

  give(typed);
}

function pick(percent: number) {
  give(percent ? { type: 'Percent', value: percent } : null);
}

function give(discount: Discount | null) {
  clearRefused();
  if (discount || props.discount) {
    emit('change', discount);
  }
}

function clearRefused() {
  refused.value = null;
  error.value = '';
}

/** The typed value as a discount; none for an empty field or a zero. */
function toDiscount(value: number | Money | null): Discount | null {
  if (value instanceof Money) {
    return value.isZero() ? null : { type: 'Amount', value };
  }

  return value ? { type: 'Percent', value } : null;
}

/** Takes a value still being typed; false while the field holds one that can't be given. */
function commit(): boolean {
  const focused = document.activeElement;
  if (focused instanceof HTMLInputElement && root.value?.contains(focused)) {
    focused.blur();
  }

  return !error.value;
}

defineExpose({ commit });
</script>
