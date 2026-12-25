<template>
  <div class="flex flex-col" :class="isMobile ? 'min-h-full' : ''">
    <PageHeader :title="title">
      <template #mobile>
        <FrappeButton
          v-if="canCreate && !isSelectionMode"
          variant="solid"
          size="md"
          icon-left="lucide-plus"
          :label="t`New`"
          @click="handleMakeNewDoc"
        />
      </template>
      <template v-if="canSelect">
        <template v-if="isSelectionMode && selectedItems.length">
          <span class="self-center text-sm text-ink-gray-6">
            {{ t`${selectedItems.length} selected` }}
          </span>
          <FrappeButton
            v-if="canCancelOrders"
            theme="red"
            :label="t`Cancel orders`"
            @click="isCancelOpen = true"
          />
          <FrappeDropdown v-else :options="actionOptions" align="end">
            <template #trigger>
              <FrappeButton>{{ t`Create` }}</FrappeButton>
            </template>
          </FrappeDropdown>
          <FrappeDropdown v-if="canPublish" :options="storeOptions" align="end">
            <template #trigger>
              <FrappeButton :loading="isPublishing">{{
                t`Online store`
              }}</FrappeButton>
            </template>
          </FrappeDropdown>
        </template>
        <FrappeButton
          :label="isSelectionMode ? t`Done` : t`Select`"
          :icon-left="isSelectionMode ? 'lucide-check' : 'lucide-list-checks'"
          @click="toggleSelectionMode"
        />
      </template>
      <FrappeTextInput
        v-if="listConfig?.searchLabel && !isMobile"
        type="search"
        class="w-56"
        :model-value="search"
        :placeholder="listConfig.searchLabel"
        :aria-label="listConfig.searchLabel"
        @update:model-value="onSearch"
      >
        <template #prefix>
          <span
            aria-hidden="true"
            class="lucide-search size-4 text-ink-gray-5"
          />
        </template>
      </FrappeTextInput>
      <FrappeButton
        v-if="canExport"
        ref="exportButton"
        @click="openExportModal = true"
      >
        {{ t`Export` }}
      </FrappeButton>
      <FilterDropdown
        ref="filterDropdown"
        :schema-name="schemaName"
        @change="onFilterChange"
      />
      <FrappeButton
        v-if="canCreate"
        variant="solid"
        icon-left="lucide-plus"
        :label="t`New`"
        @click="handleMakeNewDoc"
      />
    </PageHeader>
    <MobileListToolbar
      v-if="isMobile"
      ref="mobileToolbar"
      :schema-name="schemaName"
      :search-fields="searchFields"
      :search-label="listConfig?.searchLabel"
      @change="applyFilter"
    >
      <FrappeButton
        v-if="canSelect"
        size="lg"
        :label="isSelectionMode ? t`Cancel` : t`Select`"
        @click="toggleSelectionMode"
      />
    </MobileListToolbar>
    <List
      ref="list"
      :schema-name="schemaName"
      :list-config="listConfig"
      :filters="filters"
      :can-create="canCreate"
      :is-selection-mode="isSelectionMode"
      :open-filters="openFilters"
      :max-selected="maxSelected"
      class="flex-1 flex h-full"
      @open-doc="openDoc"
      @updated-data="updatedData"
      @make-new-doc="makeNewDoc"
      @clear-filters="mobileToolbar?.clear()"
      @selected-items-changed="updateSelectedItems"
      @too-many-selected="showTooManySelected"
    />
    <MobileFooter v-if="isMobile && isSelectionMode" class="items-center">
      <span class="min-w-0 flex-1 text-base text-ink-gray-7">
        {{ t`${selectedItems.length} selected` }}
      </span>
      <FrappeButton
        v-if="canCancelOrders"
        size="lg"
        theme="red"
        variant="solid"
        :label="t`Cancel orders`"
        :disabled="!selectedItems.length"
        @click="isCancelOpen = true"
      />
      <FrappeButton
        v-else
        size="lg"
        variant="solid"
        :label="t`Create`"
        :disabled="!selectedItems.length"
        @click="isCreateSheetOpen = true"
      />
      <FrappeButton
        v-if="canPublish"
        size="lg"
        :label="t`Online store`"
        :disabled="!selectedItems.length"
        :loading="isPublishing"
        @click="isStoreSheetOpen = true"
      />
    </MobileFooter>
    <MobileOptionsSheet
      v-if="isMobile"
      v-model:open="isCreateSheetOpen"
      actions
      :title="t`Create`"
      :options="createOptions"
      @select="(value) => createInvoice(String(value))"
    />
    <MobileOptionsSheet
      v-if="isMobile && canPublish"
      v-model:open="isStoreSheetOpen"
      actions
      :title="t`Online store`"
      :options="publishOptions"
      @select="(value) => setPublished(value === 'publish')"
    />
    <CancelOrdersDialog
      v-if="canCancelOrders"
      v-model:open="isCancelOpen"
      :names="selectedItems"
      @done="onOrdersCancelled"
    />
    <ExportWizard
      v-model:open="openExportModal"
      :schema-name="schemaName"
      :page-title="pageTitle"
      :list-filters="listFilters"
    />
  </div>
</template>
<script lang="ts">
import {
  Button as FrappeButton,
  Dropdown as FrappeDropdown,
  TextInput as FrappeTextInput,
  type DropdownOptions,
} from 'frappe-ui';
import ExportWizard from 'src/components/ExportWizard.vue';
import FilterDropdown from 'src/components/FilterDropdown.vue';
import CancelOrdersDialog from 'src/components/OnlineOrder/CancelOrdersDialog.vue';
import PageHeader from 'src/components/PageHeader.vue';

import {
  getField,
  getModel,
  getSchema,
  getSearchFields,
} from 'src/frappe/registry';
import { newFrappeDoc } from 'src/frappe/documents';
import { fyo } from 'src/initFyo';
import { shortcutsKey } from 'src/utils/injectionKeys';
import { docsPathMap } from 'src/utils/docs';
import { getNewDocValues } from 'src/utils/misc';
import { docsPathRef } from 'src/utils/refs';
import { getFormRoute, openNewDoc, routeTo } from 'src/utils/ui';
import { isMobile } from 'src/utils/viewport';
import type { ListViewSettings } from 'fyo/model/types';
import type { Filter } from 'src/frappe/api';
import { defineComponent, inject, ref, type PropType } from 'vue';
import List from './List.vue';
import { getListColumns } from './listColumns';
import MobileFooter from 'src/mobile/MobileFooter.vue';
import MobileOptionsSheet from 'src/mobile/MobileOptionsSheet.vue';
import MobileListToolbar from './MobileListToolbar.vue';
import { getMobileRowLayout } from './mobileRowLayout';
import type { Invoice } from 'models/invoices/Invoice';
import { Item, type PublishResult } from 'models/baseModels/Item/Item';
import { OnlineOrder } from 'models/baseModels/OnlineOrder/OnlineOrder';
import { t } from 'fyo';
import { handleErrorWithDialog } from 'src/errorHandling';
import { showDialog, showToast } from 'src/utils/interactive';
import { getSearchFilters } from 'src/utils/listFilters';
import { ModelNameEnum } from 'models/types';

/** The most orders the server cancels at once (spec 0045 AC-16). */
const MAX_CANCELLED_ORDERS = 100;

export default defineComponent({
  name: 'ListView',
  components: {
    PageHeader,
    List,
    FilterDropdown,
    FrappeButton,
    ExportWizard,
    FrappeTextInput,
    CancelOrdersDialog,
    FrappeDropdown,
    MobileFooter,
    MobileListToolbar,
    MobileOptionsSheet,
  },
  props: {
    schemaName: { type: String, required: true },
    filters: { type: Array as PropType<Filter[]>, default: () => [] },
    pageTitle: { type: String, default: '' },
  },
  setup() {
    return {
      isMobile,
      shortcuts: inject(shortcutsKey),
      list: ref<InstanceType<typeof List> | null>(null),
      exportButton: ref<InstanceType<typeof FrappeButton> | null>(null),
      filterDropdown: ref<InstanceType<typeof FilterDropdown> | null>(null),
      mobileToolbar: ref<InstanceType<typeof MobileListToolbar> | null>(null),
    };
  },
  data() {
    return {
      listConfig: undefined,
      openExportModal: false,
      listFilters: [],
      isSelectionMode: false,
      selectedItems: [] as string[],
      invoiceSchemaNames: [] as string[],
      isCreateSheetOpen: false,
      isStoreSheetOpen: false,
      isPublishing: false,
      isCancelOpen: false,
      openFilters: getListConfig(this.schemaName).openFilters ?? [],
      dropdownFilters: getListConfig(this.schemaName).openFilters ?? [],
      search: '',
      searchTimer: 0,
    } as {
      listConfig: undefined | ListViewSettings;
      openExportModal: boolean;
      listFilters: Filter[];
      isSelectionMode: boolean;
      selectedItems: string[];
      invoiceSchemaNames: string[];
      isCreateSheetOpen: boolean;
      isStoreSheetOpen: boolean;
      isPublishing: boolean;
      isCancelOpen: boolean;
      openFilters: Filter[];
      dropdownFilters: Filter[];
      search: string;
      searchTimer: number;
    };
  },
  computed: {
    context(): string {
      return 'ListView-' + this.schemaName;
    },
    title(): string {
      if (this.pageTitle) {
        return this.pageTitle;
      }

      return getSchema(this.schemaName)?.label ?? this.schemaName;
    },
    /** The row title and the schema's search fields, as stored columns. */
    searchFields(): string[] {
      const columns = getListColumns(this.schemaName, this.listConfig);
      const title = getMobileRowLayout(this.schemaName, columns).title
        .fieldname;
      const keywords = getSearchFields(this.schemaName);
      return [...new Set(['name', title, ...keywords])].filter((fieldname) => {
        const field = getField(this.schemaName, fieldname);
        return field && !field.computed;
      });
    },
    canExport(): boolean {
      return fyo.can(this.schemaName, 'export');
    },
    canCreate(): boolean {
      return (
        getSchema(this.schemaName)?.create !== false &&
        fyo.can(this.schemaName, 'create')
      );
    },
    canCancelOrders(): boolean {
      return (
        this.schemaName === ModelNameEnum.OnlineOrder && OnlineOrder.canWork(fyo)
      );
    },
    canSelect(): boolean {
      return this.schemaName === ModelNameEnum.Item || this.canCancelOrders;
    },
    maxSelected(): number {
      return this.canCancelOrders ? MAX_CANCELLED_ORDERS : Infinity;
    },
    /** Documents that can be made from the selected items. */
    createOptions(): { value: string; label: string }[] {
      return [
        { value: ModelNameEnum.SalesQuote, label: this.t`Sales Quote` },
        { value: ModelNameEnum.SalesInvoice, label: this.t`Sales Invoice` },
        {
          value: ModelNameEnum.PurchaseInvoice,
          label: this.t`Purchase Invoice`,
        },
      ].filter(
        (option) =>
          this.invoiceSchemaNames.includes(option.value) &&
          fyo.can(option.value, 'create')
      );
    },
    /** Bulk publish is for the roles that write `show_in_store` (spec 0040 AC-8). */
    canPublish(): boolean {
      return this.schemaName === ModelNameEnum.Item && Item.canPublish();
    },
    publishOptions(): { value: string; label: string }[] {
      return [
        { value: 'publish', label: this.t`Publish on store` },
        { value: 'remove', label: this.t`Remove from store` },
      ];
    },
    storeOptions(): DropdownOptions {
      return this.publishOptions.map((option) => ({
        ...option,
        onClick: () => this.setPublished(option.value === 'publish'),
      }));
    },
    actionOptions(): DropdownOptions {
      return this.createOptions.map((option) => ({
        ...option,
        onClick: () => this.createInvoice(option.value),
      }));
    },
  },
  activated() {
    this.listConfig = getListConfig(this.schemaName);
    docsPathRef.value =
      docsPathMap[this.schemaName] ?? docsPathMap.Entries ?? '';

    this.setShortcuts();
  },
  deactivated() {
    docsPathRef.value = '';
    this.shortcuts?.delete(this.context);
  },
  methods: {
    setShortcuts() {
      if (!this.shortcuts) {
        return;
      }

      this.shortcuts.pmod.set(this.context, ['KeyN'], () => this.makeNewDoc());
      this.shortcuts.pmod.set(this.context, ['KeyE'], () =>
        this.exportButton?.$el.click()
      );
    },
    updatedData(listFilters: Filter[]) {
      this.listFilters = listFilters;
    },
    async openDoc(name: string) {
      const route = getFormRoute(this.schemaName, name);
      await routeTo(route);
    },
    async makeNewDoc() {
      if (!this.canCreate) {
        return;
      }

      const values = getNewDocValues(this.schemaName, this.filters);
      await openNewDoc(this.schemaName, values);
    },
    async handleMakeNewDoc() {
      await this.makeNewDoc();
    },
    /** A search looks past the fields the list opens filtered by, like an order's status. */
    applyFilter(filters: Filter[], orFilters: Filter[] = []) {
      const opened = this.openFilters.map(([fieldname]) => fieldname);
      const applied = orFilters.length
        ? filters.filter(([fieldname]) => !opened.includes(fieldname))
        : filters;
      this.list?.updateData(applied, orFilters);
    },
    onFilterChange(filters: Filter[]) {
      this.dropdownFilters = filters;
      this.applyDesktopFilters();
    },
    onSearch(text: string) {
      this.search = text;
      window.clearTimeout(this.searchTimer);
      this.searchTimer = window.setTimeout(this.applyDesktopFilters, 300);
    },
    applyDesktopFilters() {
      this.applyFilter(
        this.dropdownFilters,
        getSearchFilters(this.search, this.searchFields)
      );
    },
    showTooManySelected() {
      showToast({
        type: 'warning',
        message: t`Pick at most ${this.maxSelected} orders.`,
      });
    },
    async onOrdersCancelled() {
      this.selectedItems = [];
      this.isSelectionMode = false;
      await this.list?.updateData();
    },
    toggleSelectionMode() {
      this.isSelectionMode = !this.isSelectionMode;
      if (!this.isSelectionMode) {
        this.selectedItems = [];
      }
    },
    async createInvoice(value: string) {
      if (
        value === ModelNameEnum.SalesQuote ||
        value === ModelNameEnum.SalesInvoice ||
        value === ModelNameEnum.PurchaseInvoice
      ) {
        // The server prices the rows, as when the items are added in the form.
        const doc = newFrappeDoc(value) as Invoice;
        for (const itemName of this.selectedItems) {
          await doc.addItem(itemName);
        }

        const route = getFormRoute(value, doc.name!);
        await routeTo(route);
        this.selectedItems = [];
        this.isSelectionMode = false;
      }
    },

    async setPublished(publish: boolean) {
      if (this.isPublishing || !this.selectedItems.length) {
        return;
      }

      this.isPublishing = true;
      try {
        const result = await Item.setPublished(this.selectedItems, publish);
        const { error, changed, skipped } = result;
        if (error) {
          // Batches before the failed one are saved; the selection stays, so
          // trying again only changes the rest. The same lost connection may
          // fail the reload too, which must not hide the message.
          void this.list?.updateData().catch(() => undefined);
          await handleErrorWithDialog(error, undefined, true);
          if (changed || skipped.length) {
            await showPublishResult(result, publish);
          }
          return;
        }
        this.selectedItems = [];
        this.isSelectionMode = false;
        await this.list?.updateData();
        await showPublishResult(result, publish);
      } catch (error) {
        await handleErrorWithDialog(error, undefined, true);
      } finally {
        this.isPublishing = false;
      }
    },
    async updateSelectedItems(selected: string[]) {
      this.selectedItems = selected;
      this.invoiceSchemaNames = [];
      if (this.schemaName !== ModelNameEnum.Item || !selected.length) {
        return;
      }

      const schemaNames = await Item.getInvoiceSchemaNames(fyo, selected);
      // A later selection may have been answered first.
      if (this.selectedItems === selected) {
        this.invoiceSchemaNames = schemaNames;
      }
    },
  },
});

/** The count changed as a toast, and each skipped item with its reason (spec 0040 AC-8). */
async function showPublishResult(result: PublishResult, publish: boolean) {
  const { changed, skipped } = result;
  showToast({
    type: changed ? 'success' : 'info',
    message: publish
      ? t`Published on the online store: ${changed}`
      : t`Removed from the online store: ${changed}`,
  });
  if (!skipped.length) {
    return;
  }

  await showDialog({
    title: t`These items were skipped`,
    type: 'warning',
    detail: skipped.map(({ item, reason }) => `${item}: ${reason}`),
  });
}

function getListConfig(schemaName: string): ListViewSettings {
  const listConfig = getModel(schemaName)?.getListViewSettings?.(fyo);
  if (listConfig?.columns === undefined) {
    return {
      columns: ['name'],
    };
  }
  return listConfig;
}
</script>
