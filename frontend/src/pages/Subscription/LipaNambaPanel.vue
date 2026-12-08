<template>
  <section
    class="rounded-6 border border-outline-gray-1 p-4 text-ink-gray-8"
    data-testid="lipa-namba"
  >
    <h2 class="text-lg-semibold">{{ t`Pay by M-Pesa Lipa Namba` }}</h2>
    <p class="mt-2 text-base text-ink-gray-7">
      {{
        t`Send the yearly price by M-Pesa, then send us the transaction ID. We unlock your books once we confirm it.`
      }}
    </p>

    <dl class="mt-4 space-y-3 text-base">
      <div class="flex flex-wrap justify-between gap-x-4 gap-y-1">
        <dt class="text-ink-gray-6">{{ t`Network` }}</dt>
        <dd class="font-medium" data-testid="lipa-namba-network">
          {{ details.network }}
        </dd>
      </div>
      <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <dt class="text-ink-gray-6">{{ t`Lipa Namba` }}</dt>
        <dd class="flex items-center gap-2">
          <span
            class="font-medium tabular-nums"
            data-testid="lipa-namba-number"
            >{{ details.number }}</span
          >
          <FrappeButton
            size="sm"
            :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
            :label="copied ? t`Copied` : t`Copy`"
            data-testid="lipa-namba-copy"
            @click="copyNumber"
          />
        </dd>
      </div>
      <div class="flex flex-wrap justify-between gap-x-4 gap-y-1">
        <dt class="text-ink-gray-6">{{ t`Account name` }}</dt>
        <dd
          class="min-w-0 break-words font-medium"
          data-testid="lipa-namba-account"
        >
          {{ details.account_name }}
        </dd>
      </div>
      <div class="flex flex-wrap justify-between gap-x-4 gap-y-1">
        <dt class="text-ink-gray-6">{{ t`Amount` }}</dt>
        <dd
          v-if="amount"
          class="font-medium tabular-nums"
          data-testid="lipa-namba-amount"
        >
          {{ amount }}
        </dd>
        <dd v-else class="text-ink-gray-7" data-testid="lipa-namba-ask-amount">
          {{ t`Ask us in the support chat for the amount.` }}
        </dd>
      </div>
    </dl>

    <ol class="mt-4 list-decimal space-y-1 ps-5 text-base text-ink-gray-7">
      <li>{{ t`Open the M-Pesa menu on your phone.` }}</li>
      <li>{{ t`Choose Lipa kwa M-Pesa.` }}</li>
      <li>{{ t`Choose Lipa Namba.` }}</li>
      <li>{{ payStep }}</li>
    </ol>

    <p
      v-if="details.pending && details.reported_reference"
      class="mt-4 rounded-4 bg-surface-gray-2 p-3 text-base text-ink-gray-8"
      data-testid="lipa-namba-pending"
    >
      {{
        t`Waiting for confirmation of M-Pesa payment ${details.reported_reference}. The lock lifts as soon as we confirm it.`
      }}
    </p>

    <form class="mt-4 space-y-2" novalidate @submit.prevent="send">
      <label class="block text-base text-ink-gray-7" :for="inputId">
        {{ t`M-Pesa transaction ID` }}
      </label>
      <div class="flex flex-wrap items-start gap-2">
        <FrappeTextInput
          :id="inputId"
          v-model="reference"
          class="min-w-0 flex-1 basis-48 uppercase"
          autocomplete="off"
          autocapitalize="characters"
          spellcheck="false"
          maxlength="40"
          :aria-invalid="!!fieldError"
          :aria-describedby="`${inputId}-help`"
          data-testid="lipa-namba-reference"
        />
        <FrappeButton
          type="submit"
          variant="solid"
          :label="t`Send`"
          :loading="isSending"
          data-testid="lipa-namba-send"
        />
      </div>
      <p :id="`${inputId}-help`" class="text-sm text-ink-gray-6">
        {{
          t`It is in the M-Pesa message you get after paying, for example QAB12CD34E.`
        }}
      </p>
      <p
        v-if="fieldError"
        role="alert"
        class="text-base text-ink-red-6"
        data-testid="lipa-namba-error"
      >
        {{ fieldError }}
      </p>
    </form>

    <div
      v-if="canChat && (unsent || !amount)"
      class="mt-3 flex flex-wrap items-center gap-3"
    >
      <FrappeButton
        icon-left="lucide-message-circle"
        :label="t`Chat with support`"
        data-testid="lipa-namba-chat"
        @click="openSupportChat"
      />
    </div>
  </section>
</template>

<script setup lang="ts">
import {
  Button as FrappeButton,
  TextInput as FrappeTextInput,
} from 'frappe-ui';
import { t } from 'fyo';
import {
  REPORT_UNSENT,
  formatLipaAmount,
  hasErrorType,
  isValidLipaReference,
  reportLipaNamba,
  type LipaNamba,
} from 'src/utils/subscription';
import { hasSupportChat, openSupportChat } from 'src/utils/supportChat';
import { computed, ref } from 'vue';

const props = defineProps<{ details: LipaNamba }>();
const emit = defineEmits<{ reported: [reference: string] }>();

const inputId = 'lipa-namba-reference';
const reference = ref('');
const isSending = ref(false);
const fieldError = ref<string | null>(null);
// The report didn't reach billing, so the support chat is the way to send it (spec 0034 AC-8).
const unsent = ref(false);
const copied = ref(false);
// Set once at startup from the boot, so it needs no reactivity.
const canChat = hasSupportChat();

const amount = computed(() => formatLipaAmount(props.details));
const payStep = computed(() => {
  const number = props.details.number;
  return amount.value
    ? t`Enter the number ${number}, the amount ${amount.value} and your PIN.`
    : t`Enter the number ${number}, the amount we give you and your PIN.`;
});

async function copyNumber() {
  try {
    await navigator.clipboard.writeText(props.details.number);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2000);
  } catch {
    // Without clipboard access the number is still on screen to type.
  }
}

async function send() {
  unsent.value = false;
  if (!isValidLipaReference(reference.value)) {
    fieldError.value = t`Enter the transaction ID from your M-Pesa message: 8 to 12 letters and numbers.`;
    return;
  }

  fieldError.value = null;
  isSending.value = true;
  try {
    const result = await reportLipaNamba(reference.value);
    reference.value = '';
    emit('reported', result.reference);
  } catch (error) {
    unsent.value = hasErrorType(error, REPORT_UNSENT);
    fieldError.value = (error as Error).message;
  } finally {
    isSending.value = false;
  }
}
</script>
