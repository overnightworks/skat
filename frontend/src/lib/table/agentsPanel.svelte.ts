/**
 * The one agents panel of a table on a look that draws the whole surface: whether it is open, which the menu's row and
 * a free chair's key both open, and whether the server shows the agents control to the viewer, which the list in the
 * panel reports and the menu's row and the chair's key follow.
 */
export const agentsPanel = $state({ open: false, shown: false });

export function openAgentsPanel(): void {
    agentsPanel.open = true;
}

/** No panel open and no control shown, as on a table the page has just opened or left. */
export function resetAgentsPanel(): void {
    agentsPanel.open = false;
    agentsPanel.shown = false;
}
