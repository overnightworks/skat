<script module lang="ts">
    import type { Rank } from "../../routes/(start)/tables.ts";
    import { SUIT_TOKENS } from "#lib/wire.ts";

    type NumeralRank = Exclude<Rank, "ace" | "jack" | "queen" | "king">;
    type CourtRank = "jack" | "queen" | "king";

    const NUMERAL_RANKS: readonly NumeralRank[] = ["seven", "eight", "nine", "ten"];
    const COURT_RANKS: readonly CourtRank[] = ["jack", "queen", "king"];
    const COURT_GOLD = "#b8893a";

    const LEFT = 34;
    const CENTRE = 50;
    const RIGHT = 66;
    const MIDDLE_ROW = 70;
    const THREE_ROWS = [28, MIDDLE_ROW, 112];
    const FOUR_ROWS = [28, 56, 84, 112];

    function onBothSides(rows: number[]): [number, number][] {
        return [...rows.map((y): [number, number] => [LEFT, y]), ...rows.map((y): [number, number] => [RIGHT, y])];
    }

    const PIPS: Record<NumeralRank, [number, number][]> = {
        seven: [...onBothSides(THREE_ROWS), [CENTRE, 49]],
        eight: [...onBothSides(THREE_ROWS), [CENTRE, 49], [CENTRE, 91]],
        nine: [...onBothSides(FOUR_ROWS), [CENTRE, MIDDLE_ROW]],
        ten: [...onBothSides(FOUR_ROWS), [CENTRE, 42], [CENTRE, 98]],
    };
    const PIP_RADIUS = 9;
</script>

<!-- Kept out of layout with zero size: display:none would break the gradient references in Chrome. -->
<svg class="sprite" width="0" height="0" aria-hidden="true">
    <defs>
        <symbol id="suit-kreuz" viewBox="0 0 100 100">
            <circle cx="50" cy="28" r="19" />
            <circle cx="27" cy="58" r="19" />
            <circle cx="73" cy="58" r="19" />
            <circle cx="50" cy="52" r="12" />
            <path d="M45 58C45 77 40 88 30 96H70C60 88 55 77 55 58Z" />
        </symbol>
        <symbol id="suit-pik" viewBox="0 0 100 100">
            <path
                d="M50 4C62 26 93 40 93 63C93 77 82 85 70 85C62 85 56 81 53 75C54 85 58 92 67 96H33C42 92 46 85 47 75C44 81 38 85 30 85C18 85 7 77 7 63C7 40 38 26 50 4Z"
            />
        </symbol>
        <symbol id="suit-herz" viewBox="0 0 100 100">
            <path
                d="M50 92C22 69 5 52 5 32C5 17 16 7 30 7C39 7 46 12 50 21C54 12 61 7 70 7C84 7 95 17 95 32C95 52 78 69 50 92Z"
            />
        </symbol>
        <symbol id="suit-karo" viewBox="0 0 100 100">
            <path d="M50 3Q68 29 90 50Q68 71 50 97Q32 71 10 50Q32 29 50 3Z" />
        </symbol>
        <symbol id="court-king" viewBox="0 0 100 70">
            <path d="M14 52L8 14L32 34L50 6L68 34L92 14L86 52Z" />
            <rect x="14" y="56" width="72" height="9" rx="3" />
            <circle cx="8" cy="12" r="5" />
            <circle cx="50" cy="5" r="5" />
            <circle cx="92" cy="12" r="5" />
        </symbol>
        <symbol id="court-queen" viewBox="0 0 100 70">
            <path d="M10 60Q50 8 90 60Q50 42 10 60Z" />
            <circle cx="50" cy="20" r="7" />
            <circle cx="27" cy="38" r="5" />
            <circle cx="73" cy="38" r="5" />
            <rect x="10" y="60" width="80" height="6" rx="3" />
        </symbol>
        <symbol id="court-jack" viewBox="0 0 100 70">
            <path d="M12 62Q22 30 52 28Q80 28 88 62Z" />
            <path d="M58 30Q70 6 96 2Q86 18 66 36Z" />
            <rect x="10" y="60" width="80" height="7" rx="3" />
        </symbol>
        <linearGradient id="card-fill" x1="0" y1="0" x2=".4" y2="1">
            <stop offset="0" stop-color="#fffdf7" />
            <stop offset="1" stop-color="#efe9da" />
        </linearGradient>
        <linearGradient id="court-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#fbf3df" />
            <stop offset="1" stop-color="#f1e4c4" />
        </linearGradient>
        {#each NUMERAL_RANKS as rank (rank)}
            {#each SUIT_TOKENS as suit (suit)}
                <symbol id="pips-{suit}-{rank}" viewBox="0 0 100 140">
                    {#each PIPS[rank] as [x, y], pip (pip)}
                        <use
                            href="#suit-{suit}"
                            x={x - PIP_RADIUS}
                            y={y - PIP_RADIUS}
                            width={PIP_RADIUS * 2}
                            height={PIP_RADIUS * 2}
                            transform={y > MIDDLE_ROW ? `rotate(180 ${String(x)} ${String(y)})` : undefined}
                        />
                    {/each}
                </symbol>
            {/each}
        {/each}
        {#each COURT_RANKS as rank (rank)}
            <symbol id="court-frame-{rank}" viewBox="0 0 100 140">
                <rect
                    x="22"
                    y="18"
                    width="56"
                    height="104"
                    rx="5"
                    fill="url(#court-fill)"
                    stroke={COURT_GOLD}
                    stroke-width="1.3"
                />
                <rect
                    x="25.5"
                    y="21.5"
                    width="49"
                    height="97"
                    rx="3"
                    fill="none"
                    stroke={COURT_GOLD}
                    stroke-opacity=".5"
                    stroke-width=".8"
                />
                <use href="#court-{rank}" x="32" y="28" width="36" height="25" fill={COURT_GOLD} />
            </symbol>
        {/each}
    </defs>
</svg>
