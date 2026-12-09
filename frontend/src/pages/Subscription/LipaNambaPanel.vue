<template>
  <section
    class="min-w-0 rounded-6 border border-outline-gray-1 p-4 text-ink-gray-8"
    data-testid="lipa-namba"
  >
    <h2 class="text-lg-semibold">{{ t`Pay by M-Pesa Lipa Namba` }}</h2>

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
          v-if="details.amount_text"
          class="flex flex-wrap justify-between gap-x-4 gap-y-1"
        >
          <dt class="text-ink-gray-6">{{ t`Amount` }}</dt>
          <dd class="font-medium tabular-nums" data-testid="lipa-namba-amount">
            {{ details.amount_text }}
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
      class="mt-2 text-base text-ink-gray-7"
      data-testid="lipa-namba-ask"
    >
      {{ t`Ask us how to pay.` }}
    </p>

    <!-- One full width chat button and no WhatsApp button; the server still builds `whatsapp_url`, so
    WhatsApp can come back here alone (spec 0035 AC-4). -->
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
import {
  getLipaNambaInstruction,
  getLipaNambaSaveName,
  type LipaNamba,
  type SubscriptionPhase,
} from 'src/utils/subscription';
import { hasSupportChat, openSupportChat } from 'src/utils/supportChat';
import { computed, ref } from 'vue';

// `locked` and `phase` come from the same status as `details`, so a status only refresh can change the
// line while the image, number and amount stay (spec 0035 AC-2).
const props = defineProps<{
  details: LipaNamba;
  locked: boolean;
  phase: SubscriptionPhase;
}>();

const copied = ref(false);
const view = ref<HTMLDialogElement | null>(null);
const imageButton = ref<HTMLButtonElement | null>(null);
// Set once at startup from the boot, so it needs no reactivity.
const canChat = hasSupportChat();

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
