<template>
  <div class="flex flex-col overflow-y-hidden">
    <PageHeader :title="t`Subscription`" />
    <FrappeScrollArea class="min-h-0 flex-1" viewport-class="pb-10">
      <div class="mx-auto max-w-2xl space-y-4 px-3 pt-5 sm:px-5">
        <p
          v-if="!status || !isManaged(status)"
          class="text-p-base text-ink-gray-7"
        >
          {{ t`This site is not on a hosted plan.` }}
        </p>
        <section
          v-else
          class="rounded-6 border border-outline-gray-1 p-4 text-ink-gray-8"
        >
          <h2 class="text-lg-semibold">{{ heading }}</h2>
          <dl class="mt-4 space-y-3 text-base">
            <div
              v-for="row in rows"
              :key="row.label"
              class="flex flex-wrap justify-between gap-x-4 gap-y-1"
            >
              <dt class="text-ink-gray-6">{{ row.label }}</dt>
              <dd class="font-medium" :data-testid="row.testid">
                {{ row.value }}
              </dd>
            </div>
          </dl>
          <p
            v-if="startsNote"
            class="mt-4 text-base text-ink-gray-7"
            data-testid="subscription-starts-on"
          >
            {{ startsNote }}
          </p>
          <p
            v-if="lipaNambaNote && !showLipaNamba"
            class="mt-4 text-base text-ink-gray-7"
            data-testid="lipa-namba-pending-status"
          >
            {{ lipaNambaNote }}
          </p>
          <p
            v-if="status.payment_pending"
            class="mt-4 text-base text-ink-gray-7"
            data-testid="payment-pending"
          >
            {{
              t`Payment pending. The lock lifts as soon as your payment is confirmed.`
            }}
          </p>
        </section>
        <section
          v-if="showPlans"
          class="rounded-6 border border-outline-gray-1 p-4 text-ink-gray-8"
          data-testid="subscription-plans"
        >
          <h2 class="text-lg-semibold">{{ t`Plans` }}</h2>
          <div
            v-if="billingError"
            role="alert"
            class="mt-4 flex flex-wrap items-center justify-between gap-3 text-base"
          >
            <p class="text-ink-red-6">{{ billingError }}</p>
            <FrappeButton
              :label="t`Retry`"
              :loading="isRefreshing"
              @click="refresh(true)"
            />
          </div>
          <p
            v-else-if="!status?.offered_provider"
            class="mt-4 text-base text-ink-gray-7"
          >
            {{ t`Finish setup first.` }}
          </p>
          <ul v-else class="mt-4 space-y-3">
            <li
              v-for="plan in status?.plans ?? []"
              :key="plan.billing_period"
              class="flex flex-wrap items-center justify-between gap-3"
              :data-testid="`plan-${plan.billing_period}`"
            >
              <div class="min-w-0 text-base">
                <p class="font-medium">{{ getPlanLabel(plan) }}</p>
                <p class="text-ink-gray-6">{{ formatPlanPrice(plan) }}</p>
              </div>
              <FrappeButton
                variant="solid"
                :label="t`Subscribe`"
                :loading="checkoutPeriod === plan.billing_period"
                :disabled="!!checkoutPeriod"
                @click="subscribe(plan)"
              />
            </li>
          </ul>
          <p
            v-if="checkoutError"
            role="alert"
            class="mt-3 text-base text-ink-red-6"
          >
            {{ checkoutError }}
          </p>
        </section>
        <LipaNambaPanel
          v-if="showLipaNamba && status?.lipa_namba"
          :details="status.lipa_namba"
          @reported="refresh()"
        />
        <section
          v-if="canChat"
          class="flex flex-wrap items-center justify-between gap-3 rounded-6 border border-outline-gray-1 p-4 text-base text-ink-gray-8"
        >
          <p>{{ t`Questions about your subscription?` }}</p>
          <FrappeButton
            icon-left="lucide-message-circle"
            :label="t`Chat with support`"
            data-testid="subscription-support-chat"
            @click="openSupportChat"
          />
        </section>
      </div>
    </FrappeScrollArea>
  </div>
</template>

<script setup lang="ts">
import {
  Button as FrappeButton,
  ScrollArea as FrappeScrollArea,
} from 'frappe-ui';
import { t } from 'fyo';
import PageHeader from 'src/components/PageHeader.vue';
import LipaNambaPanel from 'src/pages/Subscription/LipaNambaPanel.vue';
import { subscriptionStatus } from 'src/utils/refs';
import {
  formatPlanPrice,
  getPlanLabel,
  getLipaNambaPendingNote,
  getSubscriptionDetails,
  getSubscriptionStartsNote,
  hasErrorType,
  isCheckoutReturn,
  isManaged,
  PAYMENT_UNAVAILABLE,
  refreshSubscriptionStatus,
  shouldShowLipaNamba,
  startCheckout,
  type SubscriptionPlan,
} from 'src/utils/subscription';
import { hasSupportChat, openSupportChat } from 'src/utils/supportChat';
import { computed, onActivated, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';

const route = useRoute();
const router = useRouter();
const status = subscriptionStatus;
const isRefreshing = ref(false);
const loadError = ref<string | null>(null);
const checkoutPeriod = ref<SubscriptionPlan['billing_period'] | null>(null);
const checkoutError = ref<string | null>(null);
// Subscribe failed with a ClickPesa outage, so Lipa Namba is offered until the page opens again (spec 0034 AC-1).
const checkoutUnavailable = ref(false);

// Set once at startup from the boot, so it needs no reactivity.
const canChat = hasSupportChat();
const startsNote = computed(() => getSubscriptionStartsNote(status.value));
// An active plan is changed with the provider, and a PayPal subscription waiting for its first payment
// needs no second checkout (PayPal would refuse it), so neither offers plans (spec 0008 AC-21).
const showPlans = computed(
  () =>
    !!status.value &&
    isManaged(status.value) &&
    status.value.can_subscribe &&
    status.value.phase !== 'active' &&
    !startsNote.value
);
// The panel shows its own copy, so the status card shows the note only while the panel is hidden (spec 0034 AC-9).
const lipaNambaNote = computed(() =>
  getLipaNambaPendingNote(status.value?.lipa_namba)
);
const showLipaNamba = computed(
  () =>
    showPlans.value &&
    shouldShowLipaNamba(status.value, checkoutUnavailable.value)
);
const billingError = computed(
  () => loadError.value ?? status.value?.plans_error ?? null
);
const details = computed(() =>
  status.value ? getSubscriptionDetails(status.value) : null
);
const heading = computed(() => details.value?.heading ?? '');
const rows = computed(() => details.value?.rows ?? []);

async function refresh(pull = false) {
  isRefreshing.value = true;
  try {
    await refreshSubscriptionStatus({ pull });
    loadError.value = null;
  } catch {
    loadError.value = t`Couldn't reach billing. Try again.`;
  } finally {
    isRefreshing.value = false;
  }
}

async function subscribe(plan: SubscriptionPlan) {
  checkoutPeriod.value = plan.billing_period;
  checkoutError.value = null;
  try {
    window.location.href = await startCheckout(plan.billing_period);
    checkoutUnavailable.value = false;
  } catch (error) {
    checkoutError.value = (error as Error).message;
    checkoutUnavailable.value = hasErrorType(error, PAYMENT_UNAVAILABLE);
    checkoutPeriod.value = null;
  }
}

// The page is kept alive, so it fetches the status again each time it opens. Back from checkout,
// the server pulls fresh state from billing, and the shared ref clears the banner without a reload (AC-12).
onActivated(() => {
  checkoutPeriod.value = null;
  checkoutUnavailable.value = false;
  const returned = isCheckoutReturn(route.query);
  if (returned) {
    void router.replace({ query: {} });
  }

  void refresh(returned);
});
</script>
