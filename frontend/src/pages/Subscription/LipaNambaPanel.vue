<template>
  <section
    class="min-w-0 rounded-6 border border-outline-gray-1 p-4 text-ink-gray-8"
    data-testid="lipa-namba"
  >
    <h2 class="text-lg-semibold">{{ t`Pay by M-Pesa Lipa Namba` }}</h2>

    <fieldset v-if="details.prices.length > 1" class="mt-4">
      <legend class="sr-only">{{ t`Plan` }}</legend>
      <div class="grid grid-cols-2 gap-3" data-testid="lipa-namba-plans">
        <label
          v-for="price in details.prices"
          :key="price.billing_period"
          class="flex min-w-0 cursor-pointer gap-2 rounded-4 border p-3 focus-within:ring focus-within:ring-outline-gray-3"
          :class="
            isPicked(price)
              ? 'border-outline-gray-5 bg-surface-gray-1'
              : 'border-outline-gray-2'
          "
          :data-testid="`lipa-namba-plan-${price.billing_period}`"
        >
          <input
            type="radio"
            name="lipa-namba-plan"
            class="mt-0.5 shrink-0 text-ink-gray-9 focus:ring-0 focus:ring-offset-0"
            :value="price.billing_period"
            :checked="isPicked(price)"
            @change="picked = price.billing_period"
          />
          <PlanText :price="price" :saving="getSaving(price)" />
        </label>
      </div>
    </fieldset>
    <div
      v-else-if="pickedPrice"
      class="mt-4 rounded-4 border border-outline-gray-2 p-3"
      :data-testid="`lipa-namba-plan-${pickedPrice.billing_period}`"
    >
      <PlanText :price="pickedPrice" />
    </div>
    <template v-else>
      <p
        class="mt-4 text-base text-ink-gray-7"
        data-testid="lipa-namba-ask-amount"
      >
        {{ t`Ask us for the amount.` }}
      </p>
      <div
        v-if="error"
        role="alert"
        class="mt-3 flex flex-wrap items-center justify-between gap-3 text-base"
        data-testid="lipa-namba-error"
      >
        <p class="text-ink-red-6">{{ error }}</p>
        <FrappeButton
          :label="t`Retry`"
          :loading="isRefreshing"
          @click="emit('retry')"
        />
      </div>
    </template>

    <template v-if="details.image_url">
      <button
        ref="imageButton"
        type="button"
        class="mt-4 block w-full rounded-4 focus:outline-none focus-visible:ring focus-visible:ring-outline-gray-3"
        data-testid="lipa-namba-open"
        @click="openView"
      >
        <img
          :src="details.image_url"
          :alt="details.alt ?? ''"
          class="mx-auto block max-h-[70vh] max-w-full object-contain"
          data-testid="lipa-namba-image"
        />
      </button>
      <p class="mt-2 text-center text-sm">
        <a
          :href="details.image_url"
          :download="saveName"
          class="text-ink-gray-7 underline"
          data-testid="lipa-namba-save"
          >{{ t`Save image` }}</a
        >
      </p>

      <dl class="mt-4 space-y-3 text-base">
        <div
          class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1"
        >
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
        <div
          v-if="pickedPrice"
          class="flex flex-wrap justify-between gap-x-4 gap-y-1"
        >
          <dt class="text-ink-gray-6">{{ t`Amount` }}</dt>
          <dd
            class="font-medium tabular-nums"
            data-testid="lipa-namba-amount"
            aria-live="polite"
          >
            {{ pickedPrice.amount_text }}
          </dd>
        </div>
      </dl>

      <p
        class="mt-4 text-base text-ink-gray-7"
        data-testid="lipa-namba-instruction"
      >
        {{ instruction }}
      </p>
    </template>
    <p
      v-else
      class="mt-4 text-base text-ink-gray-7"
      data-testid="lipa-namba-ask"
    >
      {{ t`Ask us how to pay.` }}
    </p>

    <!-- One full width chat button and no WhatsApp button (spec 0035 AC-4). -->
    <div v-if="canChat" class="mt-4" data-testid="lipa-namba-contact">
      <FrappeButton
        variant="solid"
        class="w-full"
        icon-left="lucide-message-circle"
        :label="chatLabel"
        data-testid="lipa-namba-chat"
        @click="openSupportChat"
      />
    </div>
    <p
      v-if="!canChat && details.support_email"
      class="mt-3 break-words text-base text-ink-gray-7"
      data-testid="lipa-namba-email"
    >
      {{ emailLine }}
    </p>

    <dialog
      v-if="details.image_url"
      ref="view"
      class="m-auto max-h-full max-w-full bg-transparent p-0"
      :aria-label="details.alt ?? ''"
      data-testid="lipa-namba-view"
      @click="closeOnBackdrop"
      @close="returnFocus"
    >
      <div
        class="flex max-h-[100dvh] max-w-[100vw] flex-col items-end gap-2 p-3"
        @click.self="view?.close()"
      >
        <FrappeButton
          icon="lucide-x"
          :aria-label="t`Close`"
          data-testid="lipa-namba-close"
          @click="view?.close()"
        />
        <img
          :src="details.image_url"
          :alt="details.alt ?? ''"
          class="block max-h-[calc(100dvh-4.5rem)] max-w-full object-contain"
        />
      </div>
    </dialog>
  </section>
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import PlanText from 'src/pages/Subscription/PlanText.vue';
import {
  getLipaNambaInstruction,
  getLipaNambaSaveName,
  getPickedPrice,
  type BillingPeriod,
  type LipaNamba,
  type LipaNambaPrice,
  type SubscriptionPhase,
} from 'src/utils/subscription';
import { hasSupportChat, openSupportChat } from 'src/utils/supportChat';
import { computed, ref } from 'vue';

// `locked` and `phase` come from the same status as `details`, so a status only refresh can change the
// line while the image, number and prices stay (spec 0035 AC-2).
const props = defineProps<{
  details: LipaNamba;
  locked: boolean;
  phase: SubscriptionPhase;
  billingPeriod: string | null;
  error: string | null;
  isRefreshing: boolean;
}>();
const emit = defineEmits<{ retry: [] }>();

const picked = ref<BillingPeriod | null>(null);
const copied = ref(false);
const view = ref<HTMLDialogElement | null>(null);
const imageButton = ref<HTMLButtonElement | null>(null);
// Set once at startup from the boot, so it needs no reactivity.
const canChat = hasSupportChat();

const pickedPrice = computed(() =>
  getPickedPrice(props.details.prices, picked.value, props.billingPeriod)
);
const saveName = computed(() =>
  getLipaNambaSaveName(props.details.image_url ?? '')
);
const instruction = computed(() =>
  getLipaNambaInstruction(props.locked, props.phase)
);
// With the payment details on screen the customer has paid and sends the confirmation; without them nothing
// is paid yet, so the button stays a plain chat (spec 0035 AC-3, AC-4).
const chatLabel = computed(() =>
  props.details.image_url ? t`Send payment confirmation` : t`Chat with support`
);
const emailLine = computed(() => {
  const email = props.details.support_email ?? '';
  return t`Email us at ${email}`;
});

function isPicked(price: LipaNambaPrice) {
  return price.billing_period === pickedPrice.value?.billing_period;
}

function getSaving(price: LipaNambaPrice) {
  return price.billing_period === 'Yearly'
    ? props.details.yearly_saving_text
    : null;
}

async function copyNumber() {
  if (!props.details.number) {
    return;
  }
  try {
    await navigator.clipboard.writeText(props.details.number);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2000);
  } catch {
    // Without clipboard access the number is still on screen to type.
  }
}

/** The full screen view: a modal `<dialog>`, which closes on Escape by itself (spec 0035 AC-2). */
function openView() {
  view.value?.showModal();
}

/** A tap outside the image lands on the dialog element itself, which is the backdrop. */
function closeOnBackdrop(event: MouseEvent) {
  if (event.target === view.value) {
    view.value?.close();
  }
}

function returnFocus() {
  imageButton.value?.focus();
}
</script>

<style scoped>
/* The full screen view darkens the page behind the image (spec 0035 AC-2). */
dialog::backdrop {
  background: rgb(0 0 0 / 0.8);
}
</style>
