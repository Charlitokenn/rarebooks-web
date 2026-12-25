<template>
  <section
    class="flex flex-col gap-3"
    :aria-label="t`Work this order`"
    :aria-busy="!order.details && !order.detailsFailed"
  >
    <FrappeAlert
      v-if="order.detailsFailed"
      theme="red"
      :title="t`The order could not be read again.`"
      :dismissible="false"
      :primary-action="{
        label: t`Try again`,
        onClick: () => order.readAgain(),
      }"
    />
    <template v-if="order.details">
      <FrappeAlert
        v-if="order.details.shortages.length"
        theme="amber"
        :title="t`Not enough stock`"
        :dismissible="false"
      >
        <template #description>
          <span class="whitespace-pre-line">{{
            order.details.shortages.map(getShortageText).join('\n')
          }}</span>
        </template>
      </FrappeAlert>
      <div class="flex flex-wrap gap-2">
        <FrappeButton
          :size="size"
          icon-left="lucide-message-circle"
          label="WhatsApp"
          :href="order.details.whatsapp_url"
        />
        <FrappeButton
          :size="size"
          icon-left="lucide-phone"
          :label="t`Call`"
          :href="`tel:${order.details.phone}`"
          target="_self"
        />
        <FrappeButton
          :size="size"
          icon-left="lucide-copy"
          :label="t`Copy order link`"
          @click="copyLink"
        />
      </div>
    </template>
    <OrderDialog :order="order" />
  </section>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import { Alert as FrappeAlert, Button as FrappeButton } from 'frappe-ui';
import type { OnlineOrder } from 'models/baseModels/OnlineOrder/OnlineOrder';
import { getShortageText } from 'src/utils/onlineOrders';
import { showDialog, showToast } from 'src/utils/interactive';
import { isMobile } from 'src/utils/viewport';
import { computed, onActivated, onMounted } from 'vue';
import OrderDialog from './OrderDialog.vue';

/** Above an order's fields: what is short, how to reach the buyer, and the action dialogs (spec 0045). */
const props = defineProps<{ order: OnlineOrder }>();
const size = computed(() => (isMobile.value ? 'lg' : 'md'));

// The form reads the fields again when it is shown again; the details go with them.
let isFirst = true;
onMounted(() => props.order.loadDetails());
onActivated(() => {
  if (!isFirst) {
    void props.order.loadDetails();
  }
  isFirst = false;
});

async function copyLink() {
  const url = props.order.details!.page_url;
  try {
    await navigator.clipboard.writeText(url);
    showToast({ type: 'success', message: t`Link copied.` });
  } catch {
    // Without clipboard access the address is shown to copy by hand.
    await showDialog({ title: t`Copy order link`, detail: url });
  }
}
</script>
