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
}

export {};
