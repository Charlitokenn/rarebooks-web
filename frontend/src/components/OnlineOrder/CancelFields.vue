<template>
  <div class="flex flex-col gap-4">
    <Select
      :df="reasonField"
      :value="value.reason"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="true"
      @change="(reason: string) => (value = { ...value, reason })"
    />
    <Text
      :df="noteField"
      :value="value.note"
      :show-label="true"
      :border="true"
      :read-only="false"
      :required="value.reason === 'Other'"
      @change="(note: string) => (value = { ...value, note })"
    />
  </div>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import type { Field } from 'schemas/types';
import Select from 'src/components/Controls/Select.vue';
import Text from 'src/components/Controls/Text.vue';
import { getCancelReasons, type OrderCancel } from 'src/utils/onlineOrders';

/** Why orders are cancelled, for one order or many (spec 0045 AC-13, AC-16). */
const value = defineModel<OrderCancel>({ required: true });

const reasonField = {
  fieldname: 'cancel_reason',
  fieldtype: 'Select',
  label: t`Reason`,
  placeholder: t`Pick a reason`,
  options: getCancelReasons(),
} as Field;
const noteField = {
  fieldname: 'cancel_note',
  fieldtype: 'Text',
  label: t`Note`,
  placeholder: t`Only staff see this`,
} as Field;
</script>
