<template>
  <Modal
    :open-modal="openModal"
    :title="row ? t`Discount` : t`Sale discount`"
    :subtitle="row?.item ?? ''"
    @closemodal="$emit('close')"
  >
    <LineDiscountEditor v-if="row" ref="editor" :row="row" />
    <SaleDiscountEditor v-else ref="editor" />
    <template #actions="{ size }">
      <FrappeButton
        class="min-w-24"
        :size="size"
        variant="solid"
        :label="t`Done`"
        @mousedown.prevent
        @click="finish"
      />
    </template>
  </Modal>
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import LineDiscountEditor from 'src/components/POS/LineDiscountEditor.vue';
import SaleDiscountEditor from 'src/components/POS/SaleDiscountEditor.vue';
import Modal from 'src/components/POS/POSDialog.vue';
import { ref } from 'vue';

/** The discount sheet of a cart line, or of the whole sale without one: a dialog on the web, a bottom sheet on the phone. */
defineProps<{ openModal: boolean; row: SalesInvoiceItem | null }>();
const emit = defineEmits<{ close: [] }>();

const editor = ref<{ commit: () => boolean }>();

/**
 * A value the field refused keeps the sheet open under its message. Done takes
 * no focus on its press: the message leaving would move it from under the click.
 */
function finish() {
  if (editor.value?.commit() ?? true) {
    emit('close');
  }
}
</script>
