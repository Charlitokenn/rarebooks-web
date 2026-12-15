import { t } from 'fyo';
import type { Filter } from 'src/frappe/api';
import { fyo } from 'src/initFyo';
import { call } from 'src/web/api';
import { shallowRef } from 'vue';

const GET_POS_PROFILES = 'frappe_books.commerce.pos_profiles.get_pos_profiles';
const STORAGE_PREFIX = 'books:pos-profile:';

/** A profile the user may sell under; `name` null is the default counter (spec 0028 AC-2). */
export type AllowedPOSProfile = {
  name: string | null;
  inventory: string | null;
  open_shift: string | null;
};

/** The profile this POS sells under: null is the default counter, undefined is not picked yet. */
const current = shallowRef<string | null | undefined>(undefined);

/** The profile this POS sells under; null is the default counter, which the server reads as POS Settings'. */
export function currentPOSProfile(): string | null {
  return current.value ?? null;
}

/** Sell under the profile from now on, and remember it in this browser for this user (spec 0028 AC-3). */
export function setCurrentPOSProfile(name: string | null) {
  current.value = name;
  try {
    globalThis.localStorage?.setItem(getStorageKey(), JSON.stringify(name));
  } catch {
    // Without storage the pick lasts until the page reloads.
  }
}

/** The name the POS shows for a profile; the default counter has none of its own. */
export function getPOSProfileLabel(name: string | null): string {
  return name ?? t`Default counter`;
}

/** The profiles the server lets the user sell under, with their location and open shift. */
export async function getAllowedPOSProfiles(): Promise<AllowedPOSProfile[]> {
  return await call<AllowedPOSProfile[]>(GET_POS_PROFILES);
}

/**
 * Load the allowed profiles and settle the current one: the one in use if
 * still allowed, else the one this browser remembers, else the only one.
 * `picked` is false when the user has several and must pick (spec 0028 AC-3).
 */
export async function loadCurrentPOSProfile(): Promise<{
  profiles: AllowedPOSProfile[];
  picked: boolean;
}> {
  const profiles = await getAllowedPOSProfiles();
  const isAllowed = (name: string | null | undefined) =>
    name !== undefined && profiles.some((profile) => profile.name === name);

  if (isAllowed(current.value)) {
    return { profiles, picked: true };
  }

  const remembered = readRememberedProfile();
  if (isAllowed(remembered)) {
    current.value = remembered;
    return { profiles, picked: true };
  }

  // A remembered profile no longer allowed (or deleted) is dropped.
  current.value = undefined;
  if (profiles.length === 1) {
    setCurrentPOSProfile(profiles[0].name);
    return { profiles, picked: true };
  }

  return { profiles, picked: false };
}

/**
 * Filters for the held sales of the current profile. A draft saved before
 * profiles has none and counts as the POS Settings profile's (spec 0028 AC-11).
 */
export function heldSaleFilters(): { filters: Filter[]; orFilters: Filter[] } {
  const profile = currentPOSProfile();
  const unset: Filter = ['pos_profile', 'is', 'not set'];
  if (!profile) {
    return { filters: [unset], orFilters: [] };
  }

  const own: Filter = ['pos_profile', '=', profile];
  if (profile === (fyo.singles.POSSettings?.pos_profile || null)) {
    return { filters: [], orFilters: [own, unset] };
  }

  return { filters: [own], orFilters: [] };
}

function getStorageKey(): string {
  return STORAGE_PREFIX + (fyo.user ?? '');
}

function readRememberedProfile(): string | null | undefined {
  try {
    const stored = globalThis.localStorage?.getItem(getStorageKey());
    if (stored == null) {
      return undefined;
    }

    const name = JSON.parse(stored) as unknown;
    return typeof name === 'string' || name === null ? name : undefined;
  } catch {
    return undefined;
  }
}
