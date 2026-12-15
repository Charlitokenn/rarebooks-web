import { listenForInstallPrompt, registerServiceWorker } from './pwa';
import { isOnTemporaryAddress } from 'src/utils/address';
import { listenForPushClicks } from 'src/utils/pushNotifications';
import { listenForLanguageChange } from 'src/utils/language';
import { setDateNames } from 'src/utils/dateNames';
import { useTranslations } from './translations';

async function start() {
  useTranslations(window.frappe?.boot?.__messages ?? {});
  // Month and weekday names in the user's language (spec 0033 AC-18).
  setDateNames(window.frappe?.boot?.lang, window.__);
  // Load models and components after their static labels can be translated.
  await import('./mount');
}

// The app is also served at /books (the apps screen and older links), which the
// service worker's /books/ scope misses; land on /books/ so it controls the page.
if (location.pathname === '/books') {
  history.replaceState(
    history.state,
    '',
    `/books/${location.search}${location.hash}`
  );
}

listenForInstallPrompt();
// No worker on the temporary address: the open app moves to the primary address, which registers its own
// (spec 0038 AC-14).
if (!isOnTemporaryAddress()) {
  registerServiceWorker();
}
// A tapped push moves an open /books tab to its link (spec 0026 AC-11).
listenForPushClicks();
// A language picked in another tab reloads this one too (spec 0033 AC-6).
listenForLanguageChange();
void start();
