<template>
  <section v-if="history.length" :aria-label="t`History`">
    <h2 class="mb-3 text-base-semibold text-ink-gray-8">{{ t`History` }}</h2>
    <ol class="flex flex-col gap-3">
      <li v-for="(entry, index) in history" :key="index" class="text-base">
        <p class="break-words text-ink-gray-8">{{ entry.text }}</p>
        <p class="mt-0.5 text-sm text-ink-gray-5">
          <span data-books-data>{{ entry.user }}</span> ·
          {{ entry.when }}
        </p>
      </li>
    </ol>
  </section>
</template>
<script setup lang="ts">
import { t } from 'fyo';
import type { OnlineOrder } from 'models/baseModels/OnlineOrder/OnlineOrder';
import { toIsoDatetime } from 'src/frappe/values';
import { fyo } from 'src/initFyo';
import { computed } from 'vue';

/** Who did what with the order, newest first (spec 0045 AC-25). */
const props = defineProps<{ order: OnlineOrder }>();

const history = computed(() =>
  (props.order.details?.history ?? []).map((entry) => ({
    ...entry,
    when: fyo.format(new Date(toIsoDatetime(entry.when)), 'Datetime'),
  }))
);
</script>
