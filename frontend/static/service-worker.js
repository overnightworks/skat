// The worker of a browser that shows no declarative push itself. It has no fetch handler and no cache, so no release
// of it can break a page.

// A repaired worker must not wait for the last window of the old one to close.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("push", (event) => {
    const { title, ...options } = event.data.json().notification;
    // The tap reads the address from `data`; the message's own `data` stays beside it.
    const data = { navigate: options.navigate, data: options.data };
    event.waitUntil(self.registration.showNotification(title, { ...options, data }));
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    event.waitUntil(goTo(event.notification.data.navigate));
});

async function goTo(navigate) {
    // A tap never leaves Skat: an address of another origin, or none, leads to Skat's start page instead.
    const { origin } = self.location;
    const target = new URL(typeof navigate === "string" ? navigate : origin, origin);
    const address = target.origin === origin ? target.href : `${origin}/`;
    // A worker just registered controls no open page yet, and without these a tap would open a second window.
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const open = windows.find((client) => client.url.startsWith(address));
    await (open ? open.focus() : self.clients.openWindow(address));
}
