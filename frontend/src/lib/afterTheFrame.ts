/**
 * Calls `then` in the frame after the one the page draws now and answers how to call that off. The first callback
 * still belongs to the frame being drawn, so it waits for the second; what `then` does costs that frame nothing.
 * Called inside a frame's callback, where the first callback is the next frame's already, it waits two frames.
 */
export function afterTheFrame(then: () => void): () => void {
    let frame = requestAnimationFrame(() => {
        frame = requestAnimationFrame(then);
    });
    return () => {
        cancelAnimationFrame(frame);
    };
}
