<template>
  <Modal
    :open-modal="openModal"
    :title="t`Choose a POS profile`"
    :subtitle="t`Sales, stock and the shift follow the profile you sell under.`"
    size="lg"
    :dismissible="dismissible"
    @closemodal="$emit('dismiss')"
  >
    <ul
      class="flex flex-col divide-y divide-outline-gray-1 overflow-hidden rounded-6 border border-outline-gray-1"
      :aria-label="t`POS profiles`"
      data-testid="pos-profile-picker"
    >
      <li v-for="profile in profiles" :key="profile.name ?? ''">
        <button
          type="button"
          class="flex w-full items-center gap-3 px-3 text-start transition-colors hover:bg-surface-gray-2 focus-visible:bg-surface-gray-2 focus-visible:outline-none"
          :class="isMobile ? 'min-h-16 py-3' : 'min-h-14 py-2.5'"
          :aria-current="isCurrent(profile) ? 'true' : undefined"
          @click="$emit('pick', profile.name)"
        >
          <span
            class="flex size-9 shrink-0 items-center justify-center rounded-full bg-surface-gray-2 text-ink-gray-6"
          >
            <FrappeIcon icon="lucide-store" class="size-4" />
          </span>
          <span class="flex min-w-0 flex-1 flex-col gap-0.5">
            <span class="truncate text-base-medium text-ink-gray-8">
              {{ getPOSProfileLabel(profile.name) }}
            </span>
            <span class="truncate text-sm text-ink-gray-5">
              {{ profile.inventory || t`No location set` }}
            </span>
          </span>
          <FrappeBadge
            :theme="profile.open_shift ? 'green' : 'gray'"
            :label="profile.open_shift ? t`Shift open` : t`No open shift`"
          />
          <FrappeIcon
            v-if="isCurrent(profile)"
            icon="lucide-check"
            class="size-4 shrink-0 text-ink-gray-8"
            :aria-label="t`In use`"
          />
        </button>
      </li>
    </ul>

    <template #actions="{ size }">
      <FrappeButton
        :size="size"
        class="min-w-24"
        :variant="isMobile ? 'subtle' : 'ghost'"
        @click="$emit('dismiss')"
        >{{ dismissible ? t`Cancel` : t`Back` }}</FrappeButton
      >
    </template>
  </Modal>
</template>

<script setup lang="ts">
import {
  Badge as FrappeBadge,
  Button as FrappeButton,
  Icon as FrappeIcon,
} from 'frappe-ui';
import { t } from 'fyo';
import Modal from 'src/components/POS/POSDialog.vue';
import {
  getPOSProfileLabel,
  type AllowedPOSProfile,
} from 'src/utils/posProfiles';
import { isMobile } from 'src/utils/viewport';

/**
 * Picks the POS profile this device sells under, with each profile's location
 * and whether its shift is open (spec 0028 AC-3). On load it can't be
 * dismissed, only left with Back; when switching, Cancel keeps the profile.
 */
const props = defineProps<{
  openModal: boolean;
  profiles: AllowedPOSProfile[];
  current?: string | null;
  dismissible: boolean;
}>();

defineEmits<{ pick: [name: string | null]; dismiss: [] }>();

function isCurrent(profile: AllowedPOSProfile): boolean {
  return props.dismissible && profile.name === props.current;
}
</script>
