<template>
  <div class="flex flex-col gap-4">
    <Link
      :df="fields.payment_method"
      :value="value.payment_method ?? undefined"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="true"
      @change="(name: string | null) => update('payment_method', name || null)"
    />
    <DateControl
      :df="fields.paid_on"
      :value="value.paid_on ?? undefined"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="true"
      @change="(date: Date | null) => update('paid_on', date)"
    />
    <Data
      :df="fields.reference"
      :value="value.reference"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="requirements.requiresReferenceId"
      @change="(text: string) => update('reference', text)"
    />
    <DateControl
      v-if="requirements.requiresClearanceDate"
      :df="fields.clearance_date"
      :value="value.clearance_date ?? undefined"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="true"
      @change="(date: Date | null) => update('clearance_date', date)"
    />
  </div>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import {
  getPaymentMethodRequirements,
  type PaymentMethodRequirements,
} from 'models/baseModels/PaymentMethod/requirements';
import type { PaymentMethodType } from 'models/types';
import type { Field } from 'schemas/types';
import Data from 'src/components/Controls/Data.vue';
import DateControl from 'src/components/Controls/Date.vue';
import Link from 'src/components/Controls/Link.vue';
import { getFrappeRows } from 'src/frappe/list';
import { fyo } from 'src/initFyo';
import type { OrderPayment } from 'src/utils/onlineOrders';
import { ref, watch } from 'vue';

/** How the buyer paid: what Mark as paid and Fulfil ask (spec 0045 AC-5). The server checks it. */
const value = defineModel<OrderPayment>({ required: true });

const fields = {
  payment_method: {
    fieldname: 'payment_method',
    fieldtype: 'Link',
    label: t`Payment method`,
    target: 'PaymentMethod',
  },
  paid_on: { fieldname: 'paid_on', fieldtype: 'Date', label: t`Paid on` },
  reference: {
    fieldname: 'reference',
    fieldtype: 'Data',
    label: t`Payment reference`,
  },
  clearance_date: {
    fieldname: 'clearance_date',
    fieldtype: 'Date',
    label: t`Clearance date`,
  },
} as Record<string, Field>;

const requirements = ref<PaymentMethodRequirements>(
  getPaymentMethodRequirements()
);
watch(
  () => value.value.payment_method,
  async (name) => {
    const [method] = name
      ? await getFrappeRows(fyo, 'PaymentMethod', [name])
      : [];
    if (name === value.value.payment_method) {
      requirements.value = getPaymentMethodRequirements(
        method?.type as PaymentMethodType | undefined,
        !!method?.requires_clearance_date
      );
    }
  },
  { immediate: true }
);

function update<Key extends keyof OrderPayment>(
  key: Key,
  part: OrderPayment[Key]
) {
  value.value = { ...value.value, [key]: part };
}
</script>
