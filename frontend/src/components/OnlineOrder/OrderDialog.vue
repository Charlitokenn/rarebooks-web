<template>
  <POSDialog
    :open-modal="!!kind"
    :title="title"
    :dismissible="!order.isActing"
    @closemodal="close"
  >
    <div v-if="kind" class="flex flex-col gap-4">
      <dl
        v-if="kind !== 'change_customer'"
        class="flex flex-col gap-1.5 text-base text-ink-gray-7"
      >
        <div class="flex justify-between gap-4">
          <dt>{{ t`Total` }}</dt>
          <dd class="text-base-semibold text-ink-gray-9" dir="ltr">
            {{ total }}
          </dd>
        </div>
        <div v-if="kind === 'fulfil'" class="flex justify-between gap-4">
          <dt class="shrink-0">{{ t`Customer` }}</dt>
          <dd class="min-w-0 break-words text-end" data-books-data>
            {{ order.party }}
          </dd>
        </div>
      </dl>

      <PaymentFields v-if="kind === 'mark_paid'" v-model="payment" />

      <p v-else-if="kind === 'mark_unpaid'" class="text-p-base text-ink-gray-7">
        {{ t`This removes the payment details from the order.` }}
        <template v-if="willExpire">
          {{ t`The time to keep its items has passed, so the order expires.` }}
        </template>
      </p>

      <template v-else-if="kind === 'fulfil'">
        <Select
          v-if="locations.length"
          :df="locationField"
          :value="location"
          :show-label="true"
          :border="true"
          :read-only="false"
          :required="true"
          @change="pickLocation"
        />
        <FrappeAlert
          v-if="shortages.length"
          theme="amber"
          :title="t`Not enough stock`"
          :dismissible="false"
        >
          <template #description>
            <span class="whitespace-pre-line">{{
              shortages.map(getShortageText).join('\n')
            }}</span>
          </template>
        </FrappeAlert>
        <template v-if="!order.is_paid">
          <div
            role="radiogroup"
            class="flex flex-col gap-2"
            :aria-label="t`Did you receive the money?`"
          >
            <span class="text-sm text-ink-gray-6">{{
              t`Did you receive the money?`
            }}</span>
            <div class="grid grid-cols-2 gap-2">
              <button
                v-for="answer in answers"
                :key="answer.value"
                type="button"
                role="radio"
                class="h-10 rounded-5 border px-3 text-base-medium"
                :class="
                  money === answer.value
                    ? 'border-outline-gray-4 bg-surface-base text-ink-gray-9 shadow-sm'
                    : 'border-outline-gray-2 text-ink-gray-7'
                "
                :aria-checked="money === answer.value"
                @click="money = answer.value"
              >
                {{ answer.label }}
              </button>
            </div>
          </div>
          <PaymentFields v-if="money === 'now'" v-model="payment" />
          <p v-else-if="money" class="text-p-sm text-ink-gray-6">
            {{ t`The invoice stays unpaid. Receive the payment on it later.` }}
          </p>
        </template>
      </template>

      <Link
        v-else-if="kind === 'change_customer'"
        :df="partyField"
        :value="party"
        :show-label="true"
        :border="true"
        :read-only="false"
        :required="true"
        @change="(name: string | null) => (party = name ?? '')"
      />

      <template v-else-if="kind === 'cancel'">
        <!-- A lone title is cut to one line, and this must be read whole. -->
        <FrappeAlert
          v-if="order.is_paid"
          theme="amber"
          :title="t`Paid`"
          :dismissible="false"
        >
          <template #description>
            {{
              t`The buyer paid ${total}. Give the money back yourself. Books posts nothing for it.`
            }}
          </template>
        </FrappeAlert>
        <CancelFields v-model="cancel" />
      </template>

      <FrappeErrorMessage class="whitespace-pre-line" :message="error" />
    </div>
    <template #actions="{ size }">
      <FrappeButton
        :size="size"
        :disabled="order.isActing"
        :label="kind === 'cancel' ? t`Keep order` : t`Close`"
        @click="close"
      />
      <FrappeButton
        :size="size"
        variant="solid"
        :theme="kind === 'cancel' ? 'red' : 'gray'"
        :loading="order.isActing"
        :label="confirmLabel"
        @click="confirm"
      />
    </template>
  </POSDialog>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import {
  Alert as FrappeAlert,
  Button as FrappeButton,
  ErrorMessage as FrappeErrorMessage,
} from 'frappe-ui';
import type {
  OnlineOrder,
  OrderDialog,
  OrderShortage,
} from 'models/baseModels/OnlineOrder/OnlineOrder';
import type { Field } from 'schemas/types';
import Link from 'src/components/Controls/Link.vue';
import Select from 'src/components/Controls/Select.vue';
import POSDialog from 'src/components/POS/POSDialog.vue';
import { fyo } from 'src/initFyo';
import {
  getCancelProblem,
  getEmptyCancel,
  getEmptyPayment,
  getFailureText,
  getPaymentValues,
  getShortageText,
  showOrderFailure,
  tryOrderAction,
} from 'src/utils/onlineOrders';
import { computed, ref, watch } from 'vue';
import CancelFields from './CancelFields.vue';
import PaymentFields from './PaymentFields.vue';

/** What each order action asks before it runs (spec 0045 AC-5, AC-6, AC-9, AC-13, AC-23). */
const props = defineProps<{ order: OnlineOrder }>();

const kind = computed(() => props.order.openDialog);
const payment = ref(getEmptyPayment(null));
const cancel = ref(getEmptyCancel());
const money = ref<'now' | 'not_yet' | null>(null);
const location = ref('');
const locations = ref<string[]>([]);
const shortages = ref<OrderShortage[]>([]);
const party = ref('');
const error = ref('');

const titles: Record<OrderDialog, () => string> = {
  mark_paid: () => t`Mark ${props.order.name!} as paid`,
  mark_unpaid: () => t`Mark ${props.order.name!} as not paid?`,
  fulfil: () => t`Fulfil ${props.order.name!}`,
  change_customer: () => t`Change customer`,
  cancel: () => t`Cancel ${props.order.name!}?`,
};
const confirmLabels: Record<OrderDialog, () => string> = {
  mark_paid: () => t`Mark as paid`,
  mark_unpaid: () => t`Mark as not paid`,
  fulfil: () => t`Fulfil`,
  change_customer: () => t`Change customer`,
  cancel: () => t`Cancel order`,
};
const title = computed(() => (kind.value ? titles[kind.value]() : ''));
const confirmLabel = computed(() =>
  kind.value ? confirmLabels[kind.value]() : ''
);
const total = computed(() =>
  fyo.format(
    props.order.grand_total,
    props.order.fieldMap.grand_total,
    props.order
  )
);
const willExpire = computed(
  () => !!props.order.hold_until && props.order.hold_until <= new Date()
);

const answers = [
  { value: 'now' as const, label: t`Yes, now` },
  { value: 'not_yet' as const, label: t`Not yet` },
];
const locationField = computed(
  () =>
    ({
      fieldname: 'location',
      fieldtype: 'Select',
      label: t`Ship from`,
      options: locations.value.map((name) => ({ value: name, label: name })),
    }) as Field
);
const partyField = {
  fieldname: 'party',
  fieldtype: 'Link',
  label: t`Customer`,
  target: 'Party',
  filters: [['role', 'in', ['Customer', 'Both']]],
} as unknown as Field;

watch(
  kind,
  (opened) => {
    if (!opened) {
      return;
    }

    // Kept as they were when it opened, while the order is read again behind it.
    const { details } = props.order;
    payment.value = getEmptyPayment(details?.payment_method ?? null);
    cancel.value = getEmptyCancel();
    money.value = null;
    error.value = '';
    party.value = props.order.party ?? '';
    locations.value = details?.locations ?? [];
    shortages.value = details?.shortages ?? [];
    location.value = '';
    if (opened === 'fulfil' && details?.ship_from) {
      void pickLocation(details.ship_from);
    }
  },
  { immediate: true }
);

function close() {
  if (!props.order.isActing) {
    props.order.openDialog = null;
  }
}

async function pickLocation(name: string) {
  location.value = name;
  if (!name) {
    return;
  }

  try {
    const found = await props.order.getShortages(name);
    if (location.value === name) {
      shortages.value = found;
    }
  } catch (failure) {
    // Fulfil checks the stock again, so it can still be tried.
    error.value = getFailureText(failure);
  }
}

/** What the action sends, or a text saying what is missing. */
function getValues(): Record<string, unknown> | string {
  switch (kind.value) {
    case 'mark_paid':
      return getPaymentValues(payment.value);
    case 'fulfil':
      return getFulfilValues();
    case 'change_customer':
      return party.value ? { party: party.value } : t`Pick a customer.`;
    case 'cancel':
      return (
        getCancelProblem(cancel.value) || {
          reason: cancel.value.reason,
          note: cancel.value.note || null,
          was_paid: !!props.order.is_paid,
        }
      );
    default:
      return {};
  }
}

function getFulfilValues(): Record<string, unknown> | string {
  if (locations.value.length && !location.value) {
    return t`Pick a location you can use.`;
  }

  const values = locations.value.length ? { location: location.value } : {};
  if (props.order.is_paid) {
    return { ...values, money: 'paid' };
  }

  if (!money.value) {
    return t`Say whether you received the money.`;
  }

  if (money.value === 'not_yet') {
    return { ...values, money: 'not_yet' };
  }

  const paid = getPaymentValues(payment.value);
  return typeof paid === 'string'
    ? paid
    : { ...values, money: 'now', payment: paid };
}

async function confirm() {
  if (!kind.value || props.order.isActing) {
    return;
  }

  const values = getValues();
  if (typeof values === 'string') {
    error.value = values;
    return;
  }

  error.value = '';
  const failure = await tryOrderAction(props.order, kind.value, values);
  if (failure && !failure.hasChanged) {
    error.value = failure.message;
    return;
  }

  props.order.openDialog = null;
  if (failure) {
    await showOrderFailure(failure);
  }
}
</script>
