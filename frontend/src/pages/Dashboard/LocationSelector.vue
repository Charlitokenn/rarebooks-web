<template>
  <template v-if="isMobile">
    <FrappeButton
      size="md"
      variant="subtle"
      icon-left="lucide-map-pin"
      icon-right="lucide-chevron-down"
      :label="selectedLabel"
      @click="isSheetOpen = true"
    />
    <MobileOptionsSheet
      v-model:open="isSheetOpen"
      :title="t`Location`"
      :options="selectOptions"
      :value="selectValue"
      @select="selectOption"
    />
  </template>
  <FrappeSelect
    v-else
    :model-value="selectValue"
    :options="selectOptions"
    :aria-label="t`Location`"
    side="bottom"
    align="end"
    @update:model-value="selectOption"
  />
</template>

<script lang="ts">
import { Button as FrappeButton, Select as FrappeSelect } from 'frappe-ui';
import MobileOptionsSheet from 'src/mobile/MobileOptionsSheet.vue';
import { isMobile } from 'src/utils/viewport';
import { defineComponent, type PropType } from 'vue';

type LocationOption = { label: string; value: string };

// A select item can't hold an empty value, so "All locations" travels as this.
const ALL = '__all__';

/** The dashboard's location picker (spec 0029 AC-14); an empty value is "All locations". */
export default defineComponent({
  name: 'LocationSelector',
  components: {
    FrappeButton,
    FrappeSelect,
    MobileOptionsSheet,
  },
  props: {
    value: { type: String, default: '' },
    options: { type: Array as PropType<LocationOption[]>, required: true },
  },
  emits: ['change'],
  setup() {
    return { isMobile };
  },
  data() {
    return { isSheetOpen: false };
  },
  computed: {
    selectOptions(): LocationOption[] {
      return this.options.map((option) => ({
        label: option.label,
        value: option.value || ALL,
      }));
    },
    selectValue(): string {
      return this.value || ALL;
    },
    selectedLabel(): string {
      return (
        this.options.find((option) => option.value === this.value)?.label ??
        this.options[0]?.label ??
        ''
      );
    },
  },
  methods: {
    selectOption(picked?: string | number | null) {
      if (typeof picked !== 'string') {
        return;
      }

      const value = picked === ALL ? '' : picked;
      if (!this.options.some((option) => option.value === value)) {
        return;
      }

      this.$emit('change', value);
    },
  },
});
</script>
