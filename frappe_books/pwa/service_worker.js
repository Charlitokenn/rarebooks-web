// The server stamps the build hash and inlines the icon, so each build installs a fresh worker.
const CACHE = "books-assets-__BUILD__";
const ASSETS = "/assets/frappe_books/books/assets/";

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
	event.waitUntil(removeOldCaches().then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
	const { request } = event;
	if (request.method !== "GET") return;

	if (request.mode === "navigate") {
		event.respondWith(fetch(request).catch(offlinePage));
		return;
	}

	const url = new URL(request.url);
	if (url.origin === location.origin && url.pathname.startsWith(ASSETS)) {
		event.respondWith(cacheFirst(request));
	}
});

// Push notifications (spec 0026 AC-11). FCM sends data only messages, so this worker shows each one;
// the page registers no Firebase onMessage handler, so an open /books tab never doubles it.
self.addEventListener("push", (event) => {
	const message = readPush(event);
	if (!message) return;
	event.waitUntil(show(message));
});

async function show(message) {
	const { small, wide } = await loadPictures(message.image);
	const options = {
		body: message.body,
		tag: message.tag || undefined,
		icon: small || ICON,
		data: { link: message.link },
	};
	if (wide) options.image = wide;
	await self.registration.showNotification(message.title, options);
}

self.addEventListener("notificationclick", (event) => {
	event.notification.close();
	const link = bookLink(event.notification.data && event.notification.data.link);
	if (!link) return;
	event.waitUntil(openBooks(link));
});

const ICON = `data:image/svg+xml,${encodeURIComponent(`__ICON__`)}`;

// The one address a push may name a picture at (spec 0052 AC-6, AC-7).
const PICTURE_PATH = "/api/method/frappe_books.notifications.item_picture";
const PICTURE_TIMEOUT = 3000;

/** The item's small and wide copies as `data:` URLs. Whatever goes wrong with one only leaves it out. */
async function loadPictures(address) {
	const url = pictureUrl(address);
	if (!url) return {};
	const controller = new AbortController();
	const timer = setTimeout(() => controller.abort(), PICTURE_TIMEOUT);
	const canShowWide = "image" in Notification.prototype;
	const [small, wide] = await Promise.all([
		loadPicture(url, "small", controller.signal),
		canShowWide ? loadPicture(url, "wide", controller.signal) : null,
	]);
	clearTimeout(timer);
	return { small, wide };
}

function pictureUrl(address) {
	if (!address) return null;
	try {
		const url = new URL(address, self.location.origin);
		return url.origin === self.location.origin && url.pathname === PICTURE_PATH ? url : null;
	} catch {
		return null;
	}
}

/** Loaded here and not by the browser, which shows a blank for a picture that fails. */
async function loadPicture(address, size, signal) {
	try {
		const url = new URL(address);
		url.searchParams.set("size", size);
		const response = await fetch(url, { credentials: "same-origin", cache: "no-store", signal });
		const type = response.headers.get("Content-Type") || "";
		if (!response.ok || !type.startsWith("image/")) return null;
		return await asDataUrl(await response.blob());
	} catch {
		return null;
	}
}

function asDataUrl(blob) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(reader.result);
		reader.onerror = () => reject(reader.error);
		reader.readAsDataURL(blob);
	});
}

/** The FCM data of a push: `{ data: { title, body, link, tag, image } }`, or those keys at the top. */
function readPush(event) {
	if (!event.data) return null;
	let payload;
	try {
		payload = event.data.json();
	} catch {
		return null;
	}
	const data = (payload && (payload.data || payload)) || {};
	const title = typeof data.title === "string" ? data.title.trim() : "";
	const link = bookLink(data.link);
	// A push with no title or a link outside /books shows nothing.
	if (!title || !link) return null;
	return {
		title,
		body: typeof data.body === "string" ? data.body : "",
		tag: typeof data.tag === "string" ? data.tag : "",
		image: typeof data.image === "string" ? data.image : "",
		link,
	};
}

/** A same origin path under /books/, else null. */
function bookLink(value) {
	if (typeof value !== "string" || !value) return null;
	let url;
	try {
		url = new URL(value, self.location.origin);
	} catch {
		return null;
	}
	if (url.origin !== self.location.origin || !url.pathname.startsWith("/books/")) return null;
	return url.href;
}

// The page moves itself on this message (src/utils/pushNotifications.ts, listenForPushClicks).
const OPEN_MESSAGE = "books-push-open";

/** Focus an open /books tab and tell it to move to the link, or open a new window there. */
async function openBooks(link) {
	const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
	const books = windows.find((client) => {
		const { pathname } = new URL(client.url);
		return pathname === "/books" || pathname.startsWith("/books/");
	});
	if (!books) {
		await self.clients.openWindow(link);
		return;
	}
	// Not `navigate()`: the app usually sits at /books, outside this worker's /books/ scope, and a worker may
	// only navigate pages it controls. A message reaches every /books tab, and the page routes in place.
	books.postMessage({ type: OPEN_MESSAGE, link });
	await books.focus();
}

async function removeOldCaches() {
	const names = await caches.keys();
	const old = names.filter((name) => name.startsWith("books-assets-") && name !== CACHE);
	await Promise.all(old.map((name) => caches.delete(name)));
}

async function cacheFirst(request) {
	const cache = await caches.open(CACHE);
	const cached = await cache.match(request);
	if (cached) return cached;

	const response = await fetch(request);
	if (response.ok) await cache.put(request, response.clone());
	return response;
}

function offlinePage() {
	const html = `<!doctype html>
<html lang="en">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Offline · RareBooks</title>
<style>
	:root { color-scheme: light dark; font-family: system-ui, sans-serif; }
	body { margin: 0; min-height: 100svh; display: grid; place-items: center; padding: 24px; box-sizing: border-box; text-align: center; }
	h1 { font-size: 18px; margin: 16px 0 8px; }
	p { margin: 0 0 20px; color: #7c7c7c; font-size: 14px; }
	button { font: inherit; font-size: 14px; padding: 8px 16px; border-radius: 8px; border: 0; background: #171717; color: #fff; }
	@media (prefers-color-scheme: dark) { button { background: #fff; color: #171717; } }
</style>
<main>
	<div style="width: 56px; margin: auto">__ICON__</div>
	<h1>You're offline</h1>
	<p>RareBooks needs a connection. Your data is safe on the server.</p>
	<button onclick="location.reload()">Try again</button>
</main>
</html>`;
	return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
}
