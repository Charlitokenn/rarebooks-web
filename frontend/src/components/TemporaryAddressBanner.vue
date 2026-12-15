<template>
  <div
    v-if="message"
    role="status"
    data-testid="temporary-address-banner"
    class="flex items-center gap-3 border-b border-outline-gray-1 bg-surface-gray-2 px-4 py-2 text-base text-ink-gray-7"
  >
    <span class="lucide-info size-4 shrink-0" aria-hidden="true" />
    <p class="min-w-0 flex-1">{{ message }}</p>
  </div>
</template>

<script setup lang="ts">
import { getTemporaryAddressMessage } from 'src/utils/address';

// The address comes from the boot and the move reloads the page, so it needs no reactivity. It can't be
// dismissed (spec 0038 AC-13).
const message = getTemporaryAddressMessage();
</script>
