declare global {
    namespace App {
        // interface Error {}
        // interface Locals {}
        // interface PageData {}
        // interface PageState {}
        // interface Platform {}
    }

    // Safari's own push manager on the window, which TypeScript's library does not name.
    interface Window {
        readonly pushManager?: PushManager;
    }

    // WebKit's own: false on a page outside the Home Screen.
    interface Navigator {
        readonly standalone?: boolean;
    }
}

export {};
