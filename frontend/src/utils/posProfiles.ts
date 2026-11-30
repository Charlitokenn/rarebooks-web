import type { Filter } from 'src/frappe/api';
import { fyo } from 'src/initFyo';
import { call } from 'src/web/api';
import { shallowRef } from 'vue';

const GET_POS_PROFILES = 'frappe_books.commerce.pos_profiles.get_pos_profiles';

/** A profile the user may sell under; `name` null is the default counter (spec 0028 AC-2). */
export type AllowedPOSProfile = {
  name: string | null;
  inventory: string | null;
  open_shift: string | null;
};

const current = shallowRef<string | null>(null);

/** The profile this POS sells under; null is the default counter, which the server reads as POS Settings'. */
export function currentPOSProfile(): string | null {
  return current.value;
}

export function setCurrentPOSProfile(name: string | null) {
  current.value = name;
}

/**
 * Filters for the held sales of the current profile. A draft saved before
 * profiles has none and counts as the POS Settings profile's (spec 0028 AC-11).
 */
export function heldSaleFilters(): { filters: Filter[]; orFilters: Filter[] } {
  const profile = current.value;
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

/** The profiles the server lets the user sell under, with their location and open shift. */
export async function getAllowedPOSProfiles(): Promise<AllowedPOSProfile[]> {
  return await call<AllowedPOSProfile[]>(GET_POS_PROFILES);
}

/** Load the allowed profiles and keep the current one if still allowed, else take the first. */
export async function loadCurrentPOSProfile(): Promise<AllowedPOSProfile[]> {
  const profiles = await getAllowedPOSProfiles();
  const kept = profiles.find(({ name }) => name === current.value);
  setCurrentPOSProfile((kept ?? profiles[0])?.name ?? null);
  return profiles;
}
