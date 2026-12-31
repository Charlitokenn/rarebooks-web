import { t } from 'fyo';
import type { FrappeDoc } from 'src/frappe/document';
import { BaseError, ConflictError, ValidationError } from 'fyo/utils/errors';
import { captureError } from 'src/utils/analytics';
import { showDialog } from 'src/utils/interactive';
import { isConnectionFailure } from 'src/web/api';
import { fyo } from './initFyo';
import { getErrorMessage } from './utils';
import type { DialogOptions, ToastOptions } from './utils/types';

function shouldNotStore(error: Error) {
  const shouldLog = (error as BaseError).shouldStore ?? true;
  return !shouldLog;
}

export async function handleError(
  logToConsole: boolean,
  error: Error,
  notifyUser = true
) {
  if (logToConsole) {
     
    console.error(error);
  }

  if (shouldNotStore(error)) {
    return;
  }

  // A validation message is the user's to fix, not a bug to report (spec 0027 AC-9).
  if (!(error instanceof ValidationError)) {
    captureError(error);
  }

  if (notifyUser) {
    const toast: ToastOptions = {
      message: isConnectionFailure(error)
        ? t`No connection`
        : (error.name ?? t`Error`),
      type: 'error',
    };
    const { showToast } = await import('src/utils/interactive');
    showToast(toast);
  }
}

export async function handleErrorWithDialog(
  error: unknown,
  doc?: FrappeDoc,
  dontThrow?: boolean
) {
  if (!(error instanceof Error)) {
    return;
  }

  const errorMessage = getErrorMessage(error, doc);
  await handleError(false, error);

  const label = getErrorLabel(error);
  const options: DialogOptions = {
    title: label,
    detail: errorMessage,
    type: 'error',
  };
  if (error instanceof ConflictError && doc?.inserted) {
    options.buttons = [
      { label: t`Reload`, action: () => doc.load(), isPrimary: true },
      { label: t`Cancel`, action: () => null, isEscape: true },
    ];
  }

  await showDialog(options);
  if (dontThrow) {
    if (fyo.store.isDevelopment) {
       
      console.error(error);
    }
    return;
  }

  throw error;
}

function getErrorLabel(error: Error) {
  const name = error.name;
  if (!name) {
    return t`Error`;
  }

  if (name === 'BaseError') {
    return t`Error`;
  }

  if (name === 'ValidationError') {
    return t`Validation error`;
  }

  if (name === 'NotFoundError') {
    return t`Not found`;
  }

  if (name === 'ForbiddenError') {
    return t`Forbidden error`;
  }

  if (name === 'DuplicateEntryError') {
    return t`Duplicate entry`;
  }

  if (name === 'LinkValidationError') {
    return t`Link validation error`;
  }

  if (name === 'MandatoryError') {
    return t`Mandatory error`;
  }

  if (name === 'SiteLockedError') {
    return t`Read only`;
  }

  if (name === 'NotImplemented') {
    return t`Error`;
  }

  if (name === 'ToDebugError') {
    return t`Error`;
  }

  return t`Error`;
}
