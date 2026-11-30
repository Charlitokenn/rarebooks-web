import { t } from 'fyo';
import { getAllDocuments } from 'src/frappe/api';
import { fyo } from 'src/initFyo';

/** The value a report or the dashboard sends for entries with no location (spec 0029 AC-11). */
export const NO_LOCATION = '__none__';

export interface LocationsBoot {
  enabled: boolean;
  /** The user may see only the locations in their User Permissions. */
  limited: boolean;
  /** The location new documents start at for this user, when they have one. */
  default: string | null;
}

function locationsBoot(): LocationsBoot | undefined {
  return globalThis.window?.frappe?.boot?.books?.locations ?? undefined;
}

/**
 * Whether income and expenses are tracked by location (spec 0029 AC-1).
 * Read from the settings, so turning it on in Settings shows the fields at once.
 */
export function locationTrackingOn(): boolean {
  const settings = fyo.singles.AccountingSettings;
  if (settings) {
    return !!settings.enable_location_tracking;
  }
  return !!locationsBoot()?.enabled;
}

/** Whether the user sees only some locations, and so never "No location". */
export function isLocationLimited(): boolean {
  return !!locationsBoot()?.limited;
}

/**
 * Whether the user sees only some locations while tracking is on. Such a user
 * can't open the Balance Sheet, the Trial Balance or account balances, which
 * stay combined for the whole site (spec 0029 AC-17).
 */
export function seesOnlySomeLocations(): boolean {
  return locationTrackingOn() && isLocationLimited();
}

/**
 * The location filter options: "All locations" (an empty value), each
 * location the user may see, and "No location" for users with no limit.
 */
export async function getLocationOptions(): Promise<
  { label: string; value: string }[]
> {
  // The server applies the user's location limit to this list.
  const rows = await getAllDocuments('Books Location', {
    fields: ['name'],
    orderBy: 'name asc',
  });
  const options = [
    { label: t`All locations`, value: '' },
    ...rows.map((row) => ({
      label: String(row.name),
      value: String(row.name),
    })),
  ];
  if (!isLocationLimited()) {
    options.push({ label: t`No location`, value: NO_LOCATION });
  }
  return options;
}

const DASHBOARD_STORAGE_PREFIX = 'books:dashboard-location:';

function dashboardStorageKey(): string {
  return DASHBOARD_STORAGE_PREFIX + (fyo.user ?? '');
}

/** The dashboard location this browser remembers for this user; '' is "All locations". */
export function rememberedDashboardLocation(): string {
  try {
    const stored = globalThis.localStorage?.getItem(dashboardStorageKey());
    return typeof stored === 'string' ? stored : '';
  } catch {
    return '';
  }
}

/** Remember the dashboard location pick in this browser, per user (spec 0029 AC-14). */
export function rememberDashboardLocation(location: string) {
  try {
    globalThis.localStorage?.setItem(dashboardStorageKey(), location);
  } catch {
    // Without storage the pick lasts until the page reloads.
  }
}

/**
 * The pick the cards first load with, before the location list arrives: the
 * remembered one while tracking is on, but never "No location" for a user
 * who may no longer see it.
 */
export function initialDashboardLocation(): string {
  if (!locationTrackingOn()) {
    return '';
  }

  const remembered = rememberedDashboardLocation();
  return remembered === NO_LOCATION && isLocationLimited() ? '' : remembered;
}

/**
 * The pick the dashboard settles on once the list arrives: the remembered one while the user may
 * still see it, else "All locations" (spec 0029 AC-14).
 */
export function settleDashboardLocation(
  options: { value: string }[],
  remembered: string
): string {
  return options.some((option) => option.value === remembered)
    ? remembered
    : '';
}
