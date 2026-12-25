<template>
  <POSDialog
    :open-modal="open"
    :title="t`Cancel ${names.length} orders?`"
    :dismissible="!isBusy"
    @closemodal="close"
  >
    <div class="flex flex-col gap-4">
      <CancelFields v-model="cancel" />
      <FrappeErrorMessage class="whitespace-pre-line" :message="error" />
    </div>
    <template #actions="{ size }">
      <FrappeButton
        :size="size"
        :disabled="isBusy"
        :label="t`Keep orders`"
        @click="close"
      />
      <FrappeButton
        :size="size"
        variant="solid"
        theme="red"
        :loading="isBusy"
        :label="t`Cancel orders`"
        @click="confirm"
      />
    </template>
  </POSDialog>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import {
  Button as FrappeButton,
  ErrorMessage as FrappeErrorMessage,
} from 'frappe-ui';
import { OnlineOrder } from 'models/baseModels/OnlineOrder/OnlineOrder';
import POSDialog from 'src/components/POS/POSDialog.vue';
import {
  getCancelProblem,
  getEmptyCancel,
  getFailureText,
  hasServerAnswer,
} from 'src/utils/onlineOrders';
import { showDialog, showToast } from 'src/utils/interactive';
import { ref, watch } from 'vue';
import CancelFields from './CancelFields.vue';

/** One reason for all the picked orders (spec 0045 AC-16). */
const props = defineProps<{ names: string[] }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ done: [] }>();

const cancel = ref(getEmptyCancel());
const error = ref('');
const isBusy = ref(false);
watch(open, (isOpen) => {
  if (isOpen) {
    cancel.value = getEmptyCancel();
    error.value = '';
  }
});

function close() {
  if (!isBusy.value) {
    open.value = false;
  }
}

async function confirm() {
  error.value = getCancelProblem(cancel.value);
  if (error.value) {
    return;
  }

  isBusy.value = true;
  try {
    const { cancelled, skipped } = await OnlineOrder.cancelMany(
      props.names,
      cancel.value.reason,
      cancel.value.note || null
    );
    open.value = false;
    emit('done');
    const message = t`${cancelled.length} orders cancelled.`;
    if (skipped.length) {
      await showDialog({
        title: message,
        type: 'warning',
        detail: skipped.map(({ name, reason }) => `${name}: ${reason}`),
      });
    } else {
      showToast({ type: 'success', message });
    }
  } catch (failure) {
    if (hasServerAnswer(failure)) {
      error.value = getFailureText(failure);
      return;
    }

    // It may have worked, so the list is read again before a second try (AC-15).
    open.value = false;
    emit('done');
    await showDialog({
      title: t`Online Orders`,
      type: 'warning',
      detail: getFailureText(failure),
    });
  } finally {
    isBusy.value = false;
  }
}
</script>
