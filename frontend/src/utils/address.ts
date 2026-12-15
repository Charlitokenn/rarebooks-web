import { t } from 'fyo';
import { getMethod } from 'src/frappe/api';
import router from 'src/router';
import { showToast } from 'src/utils/interactive';
import { hasUnsavedWork } from 'src/utils/language';
import { call } from 'src/web/api';

/** `bootinfo.books.address`, set on a hosted site only (spec 0038 AC-11). */
export interface AddressBoot {
  /** `https://` plus the primary host, or null until the control site makes the subdomain primary. */
  primary_host: string | null;
  /** The bare host name the site will move to, or null when the claim didn't send one. */
  planned_host: string | null;
}

const PRIMARY_ADDRESS = 'frappe_books.subscription.address.primary_address';
const START_MOVE = 'frappe_books.subscription.address.start_move';
const CHECK_EVERY_MS = 60_000;
const MOVING_NOTICE_MS = 2_000;
const FORBIDDEN = 403;

/** The boot's address block, or null on a site that isn't hosted. */
export function getAddressBoot(): AddressBoot | null {
  return window.frappe?.boot?.books?.address ?? null;
}

/** The site's own Frappe Cloud name, which Frappe puts in every boot. */
function getSiteName(): string | undefined {
  const sitename = window.frappe?.boot?.sitename;
  return typeof sitename === 'string' ? sitename : undefined;
}

/**
 * Whether this page runs on a hosted site's temporary address: its host is the site's own Frappe Cloud name, as
 * the server decides it (AC-8). Not read from `primary_host`, since Frappe caches each user's boot and the primary
 * address could boot with a stale null. A site that isn't hosted is never on one (AC-11, AC-14).
 */
export function isOnTemporaryAddress(
  boot: AddressBoot | null = getAddressBoot(),
  hostname: string = window.location.hostname,
  sitename: string | undefined = getSiteName()
): boolean {
  return !!boot && !!sitename && hostname.toLowerCase() === sitename;
}

/** The quiet line on the temporary address while there is no primary address yet, else null (AC-13). */
export function getTemporaryAddressMessage(
  boot: AddressBoot | null = getAddressBoot(),
  hostname: string = window.location.hostname,
  sitename: string | undefined = getSiteName()
): string | null {
  if (
    !boot ||
    boot.primary_host ||
    !isOnTemporaryAddress(boot, hostname, sitename)
  ) {
    return null;
  }

  const host = boot.planned_host;
  return host
    ? t`You're on a temporary address. We'll move you to ${host} automatically, usually within the hour.`
    : t`You're on a temporary address. We'll move you to your permanent address automatically.`;
}

let target: string | null = null;
let timer: ReturnType<typeof setInterval> | null = null;
let stopped = false;

/**
 * Moves the open app to the primary address once there is one (AC-12): checks every 60 seconds while the page
 * is visible, and moves at once when nothing has unsaved edits, else on a later route change. Never while a form
 * has unsaved edits.
 */
export function watchForPrimaryAddress(): void {
  const boot = getAddressBoot();
  if (!boot || window.location.origin === boot.primary_host || timer) {
    return;
  }

  router.afterEach(() => tryMove());
  if (boot.primary_host) {
    setTarget(boot.primary_host);
  }
  timer = setInterval(() => void checkPrimaryAddress(), CHECK_EVERY_MS);
}

async function checkPrimaryAddress(): Promise<void> {
  if (stopped || document.visibilityState !== 'visible') {
    return;
  }

  try {
    const { primary_host } = await getMethod<{ primary_host: string | null }>(
      PRIMARY_ADDRESS
    );
    if (primary_host === window.location.origin) {
      // Already there: a cached boot said otherwise.
      stop();
    } else if (primary_host) {
      setTarget(primary_host);
    }
  } catch (error) {
    if ((error as { status?: number }).status === FORBIDDEN) {
      stop();
    }
  }
}

function setTarget(host: string): void {
  target = host;
  tryMove();
}

function tryMove(): void {
  if (!target || stopped || hasUnsavedWork()) {
    return;
  }
  void move(target);
}

async function move(host: string): Promise<void> {
  stop();
  showToast({
    type: 'info',
    message: t`Moving you to ${new URL(host).host}`,
    duration: 'short',
  });
  // The router's own base, so the path keeps `/books` and the query.
  const path = router.resolve(router.currentRoute.value.fullPath).href;
  await Promise.all([wait(MOVING_NOTICE_MS), unregisterServiceWorkers()]);

  let url = `${host}${path}`;
  try {
    ({ url } = await call<{ url: string }>(START_MOVE, { path }));
  } catch {
    // The owner signs in on the primary address instead.
  }
  window.location.assign(url);
}

function stop(): void {
  stopped = true;
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

/** The worker of this address only; the primary address registers its own (AC-12, AC-14). */
async function unregisterServiceWorkers(): Promise<void> {
  if (!('serviceWorker' in navigator)) {
    return;
  }

  try {
    const registrations = await navigator.serviceWorker.getRegistrations();
    await Promise.all(
      registrations.map((registration) => registration.unregister())
    );
  } catch {
    // A worker left behind on the old address does no harm.
  }
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
