import {
  call as frappeCall,
  setConfig,
  type FrappeResourceError,
} from 'frappe-ui';
import type { AddressBoot } from 'src/utils/address';
import {
  BaseError,
  ConflictError,
  DuplicateEntryError,
  ForbiddenError,
  LinkValidationError,
  MandatoryError,
  NotFoundError,
  SiteLockedError,
  ValidationError,
} from 'fyo/utils/errors';
import type { BootUserPermissions } from 'fyo/utils/permissions';
import { t } from 'fyo/utils/translation';
import { subscriptionStatus } from 'src/utils/refs';
import { ignoreError, type AnalyticsBoot } from 'src/utils/analytics';
import type { PushBoot } from 'src/utils/pushNotifications';
import type { SupportChat } from 'src/utils/supportChat';
import {
  fetchLockStatus,
  getLockNotice,
  isLockErrorType,
  type SubscriptionStatus,
} from 'src/utils/subscription';
import type { DeskTheme } from 'src/utils/theme';
import type { ChartOfAccounts } from 'utils/types';
import type { LocationsBoot } from 'src/utils/locations';
import type { LanguageBoot } from 'src/utils/language';
import { ref } from 'vue';
import {
  parseServerMessages,
  showServerMessages,
} from 'src/frappe/serverMessages';

type ErrorClass = new (message: string, shouldStore?: boolean) => BaseError;

const errorClassByType: Record<string, ErrorClass | undefined> = {
  DuplicateEntryError,
  LinkExistsError: LinkValidationError,
  MandatoryError,
  QueryDeadlockError: ValidationError,
  TimestampMismatchError: ConflictError,
};

const errorClassByStatus: Record<number, ErrorClass | undefined> = {
  403: ForbiddenError,
  404: NotFoundError,
  409: ValidationError,
  417: ValidationError,
};

/** Browsers reject fetch with these messages when the network is down. */
const CONNECTION_FAILURE = /failed to fetch|load failed|networkerror/i;

/**
 * How often a request the database rolled back is sent, and the longest first
 * wait between two tries, which then doubles. The waits are random, so counters
 * that met once don't meet again on the next try.
 */
const ROLLED_BACK_TRIES = 6;
const ROLLED_BACK_WAIT = 150;

const LOGIN_URL = `/login?redirect-to=${encodeURIComponent('/books/')}`;

// frappe-ui passes `_server_messages` from a successful `call()` here; set before any call.
setConfig('serverMessagesHandler', (raw: string[]) => {
  void showServerMessages(parseServerMessages(raw));
});

/** Whether the last request failed because the server could not be reached. */
export const hasLostConnection = ref(false);

export interface CallOptions {
  /** Build a lock error from the stored status, without fetching a fresh one (the status call itself). */
  skipLockStatus?: boolean;
  /** Send again what the database rolled back; only for a method that never commits partway. */
  retryRolledBack?: boolean;
}

export async function call<T>(
  method: string,
  args: Record<string, unknown> = {},
  options: CallOptions = {}
): Promise<T> {
  try {
    const send = () => reachServer(() => frappeCall<T>(method, args));
    return await (options.retryRolledBack
      ? retryRolledBack(
          send,
          (error) => (error as FrappeResourceError).exc_type
        )
      : send());
  } catch (error) {
    await leaveIfSessionExpired((error as FrappeResourceError).status);
    throw await toBooksError(error, options);
  }
}

/**
 * Sends a request again when another one changed the same rows at the same
 * moment, as when two counters sell to the walk in customer at once. Only
 * `QueryDeadlockError` counts: with it the database undid everything the request
 * wrote, so nothing is saved or paid twice. After any other failure, a lost
 * connection too, the first try may have been saved.
 */
export async function retryRolledBack<T>(
  send: () => Promise<T>,
  getErrorType: (error: unknown) => string | undefined
): Promise<T> {
  for (let tried = 1; ; tried++) {
    try {
      return await send();
    } catch (error) {
      const isRolledBack = getErrorType(error) === 'QueryDeadlockError';
      if (!isRolledBack || tried === ROLLED_BACK_TRIES) {
        throw error;
      }

      const longest = ROLLED_BACK_WAIT * 2 ** (tried - 1);
      await new Promise((resolve) =>
        setTimeout(resolve, Math.random() * longest)
      );
    }
  }
}

/** Runs a request and notes whether the server could be reached. */
export async function reachServer<T>(request: () => Promise<T>): Promise<T> {
  try {
    const response = await request();
    hasLostConnection.value = false;
    return response;
  } catch (error) {
    hasLostConnection.value = isConnectionFailure(error);
    if (hasLostConnection.value) {
      ignoreError(error);
    }
    throw error;
  }
}

/** The status a lock notice is worded from, and whether it was fetched just now. */
export interface LockStatus {
  status: SubscriptionStatus | null;
  fresh: boolean;
}

/** A fyo error for a server error, so forms treat it like their own. */
export function getServerError(
  message: string,
  excType?: string,
  status?: number,
  lockStatus?: LockStatus
): Error {
  // Before the status map, so a 403 SiteLockedError never reads as ForbiddenError.
  if (isLockErrorType(excType)) {
    return withServerDetails(
      getLockError(excType, lockStatus),
      excType,
      status
    );
  }

  // The database's own text means nothing to a user, and Frappe sends it empty.
  if (excType === 'QueryDeadlockError') {
    message = t`Something else changed at the same moment. Try again.`;
  }

  const ServerError =
    errorClassByType[excType ?? ''] ?? errorClassByStatus[status ?? 0];
  const error = ServerError
    ? new ServerError(message, false)
    : new Error(message);
  return withServerDetails(error, excType, status);
}

/** Analytics reports a server error by these, never by its message (spec 0027 AC-9). */
function withServerDetails(error: Error, excType?: string, status?: number) {
  return Object.assign(error, { excType, status });
}

/**
 * For a lock type refusal, waits for a fresh status before the notice is built, so the
 * first refusal after midnight already shows the current phase's text (spec 0007 AC-6):
 * always for `InReadOnlyMode`, which may be Frappe's own maintenance mode, and for
 * `SiteLockedError` only while the browser still thinks the site is open. The banner
 * updates too, since the fresh status is shared. Undefined for any other error.
 */
export async function getLockStatus(
  excType?: string,
  { skipLockStatus = false }: CallOptions = {}
): Promise<LockStatus | undefined> {
  if (!isLockErrorType(excType)) {
    return undefined;
  }

  const stored = { status: subscriptionStatus.value, fresh: false };
  const needsFresh =
    excType === 'InReadOnlyMode' || !subscriptionStatus.value?.locked;
  if (skipLockStatus || !needsFresh) {
    return stored;
  }

  try {
    return { status: await fetchLockStatus(), fresh: true };
  } catch {
    return stored;
  }
}

/** A refused write shows the locked banner's text (AC-8), or the maintenance text (spec 0007 AC-5). */
function getLockError(
  excType?: string,
  lockStatus?: LockStatus
): SiteLockedError {
  const { status, fresh } = lockStatus ?? {
    status: subscriptionStatus.value,
    fresh: false,
  };
  return new SiteLockedError(
    getLockNotice(status, fresh ? excType : undefined)
  );
}

/** Sends the user to log in, and back to Books after. */
export function redirectToLogin() {
  window.location.href = LOGIN_URL;
}

/**
 * Frappe answers 401 when the session has ended, and 403 once the session is
 * gone from the browser, as after a logout elsewhere. As in Desk, the user goes
 * to log in and the request never settles, so no error shows meanwhile.
 */
export async function leaveIfSessionExpired(status?: number): Promise<void> {
  if (status === 401 || (status === 403 && hasGuestCookie())) {
    redirectToLogin();
    await new Promise(() => {});
  }
}

/** Frappe deletes the `user_id` cookie, or sets it to Guest, when a session ends. */
function hasGuestCookie(): boolean {
  const cookies = new URLSearchParams(document.cookie.split('; ').join('&'));
  const user = cookies.get('user_id');
  return !user || user === 'Guest';
}

/** Any answer from the server, even an error, means the connection is back. */
export async function checkConnection(): Promise<void> {
  await call('frappe.ping').catch(() => undefined);
}

export function isConnectionFailure(error: unknown): boolean {
  return error instanceof TypeError && CONNECTION_FAILURE.test(error.message);
}

async function toBooksError(
  error: unknown,
  options: CallOptions
): Promise<unknown> {
  if (!isServerError(error)) {
    return error;
  }

  const lockStatus = await getLockStatus(error.exc_type, options);
  return getServerError(
    error.messages.join('\n'),
    error.exc_type,
    error.status,
    lockStatus
  );
}

function isServerError(error: unknown): error is FrappeResourceError {
  return (
    error instanceof Error &&
    Array.isArray((error as FrappeResourceError).messages)
  );
}

declare global {
  interface Window {
    csrf_token?: string;
    frappe: {
      csrf_token?: string;
      boot?: {
        lang?: string;
        /** Frappe's translations for the user's language. */
        __messages?: Record<string, string>;
        /** Added by the Books page from the user's language. */
        layout_direction?: 'ltr' | 'rtl';
        developer_mode?: number;
        versions?: Record<string, string | undefined>;
        user?: BootUserPermissions & {
          name?: string;
          /** The dashboard greets the user by it (scope feature 24). */
          first_name?: string | null;
        };
        user_info?: Record<string, { fullname?: string }>;
        time_zone?: { system: string; user?: string };
        /** The user's Frappe desk theme. */
        desk_theme?: DeskTheme;
        /** Frappe's system defaults, such as its number precisions. */
        sysdefaults?: {
          float_precision?: string;
          currency_precision?: string;
          number_format?: string;
          rounding_method?: string;
          /** The company a hosted sign up named, set when the site is claimed (spec 0014 AC-22). */
          books_signup_company?: string;
        };
        /** Added by `frappe_books.boot.extend_bootinfo`. */
        books?: {
          country_code: string;
          charts_of_accounts: ChartOfAccounts[];
          indian_states: Record<string, string>;
          print_style: string;
          /** The trial clock and lock state (spec 0005). */
          subscription?: SubscriptionStatus;
          /** The signed tawk.to visitor, or null when the chat is off (spec 0009). */
          support_chat?: SupportChat | null;
          /** The public Firebase config, or null when push is off (spec 0026). */
          push?: PushBoot | null;
          /** The PostHog settings, or null when analytics is off (spec 0027 AC-1). */
          analytics?: AnalyticsBoot | null;
          /** The number format Frappe's importer reads for this user (spec 0025 AC-17). */
          number_format?: string;
          /** Location tracking, the user's limit and default location (spec 0029). */
          locations?: LocationsBoot;
          /** The language picker: this user's language and the ones they can pick (spec 0033). */
          language?: LanguageBoot;
          /** The primary and planned addresses on a hosted site, else null (spec 0038 AC-11). */
          address?: AddressBoot | null;
          /** Whether the online store was ever opened (spec 0045 AC-20). */
          store_opened?: boolean;
        };
        app_data?: { app_name: string; app_logo_url?: string | null }[];
        docs?: { doctype: string; name: string; symbol?: string | null }[];
        [key: string]: unknown;
      };
    };
  }
}
