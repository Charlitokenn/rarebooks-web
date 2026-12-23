<template>
  <div class="flex min-w-0 flex-col gap-1.5">
    <span v-if="showLabel" class="text-sm text-ink-gray-6">{{ df.label }}</span>
    <template v-if="url">
      <!-- break-all: an address has no spaces to wrap at, and a phone is 375px wide. -->
      <span
        class="break-all text-base text-ink-gray-8"
        data-testid="url-value"
        >{{ url }}</span
      >
      <div class="flex flex-wrap gap-2">
        <FrappeButton
          size="sm"
          :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
          :label="copied ? t`Copied` : t`Copy`"
          @click="copy"
        />
        <FrappeButton
          size="sm"
          icon-left="lucide-external-link"
          :label="t`Open`"
          @click="open"
        />
      </div>
    </template>
    <span v-else class="text-base text-ink-gray-6" data-testid="url-value">{{
      df.placeholder
    }}</span>
    <span v-if="showLabel && df.sub_label" class="text-sm text-ink-gray-6">{{
      df.sub_label
    }}</span>
  </div>
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import type { Field } from 'schemas/types';
import { computed, ref } from 'vue';

/**
 * A read only web address with Copy and Open, such as the store address
 * (spec 0040 AC-19). Empty, it shows the field's placeholder.
 */
const props = withDefaults(
  defineProps<{
    df: Field;
    value?: unknown;
    showLabel?: boolean;
  }>(),
  { showLabel: false }
);

const copied = ref(false);
const url = computed(() =>
  typeof props.value === 'string' ? props.value : ''
);

async function copy() {
  try {
    await navigator.clipboard.writeText(url.value);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2000);
  } catch {
    // Without clipboard access the address is still on screen to select.
  }
}

function open() {
  window.open(url.value, '_blank', 'noopener');
}
</script>
