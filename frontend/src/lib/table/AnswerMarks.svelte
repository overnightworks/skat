<script lang="ts">
    import { ANSWER_MARK_WORDS, type AnswerMark } from "#lib/giveUp.ts";

    const { mark }: { mark: AnswerMark | undefined } = $props();
</script>

{#if mark === "declined"}
    <span class="mark declined" title={ANSWER_MARK_WORDS.declined}>
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2.8"
            stroke-linecap="round"
            aria-hidden="true"
        >
            <path d="M6 6l12 12M18 6L6 18" />
        </svg>
    </span>
{:else if mark === "agreed"}
    <span class="mark agreed" title={ANSWER_MARK_WORDS.agreed}>
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="3"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <path d="M5 12.5l4.5 4.5L19 7" />
        </svg>
    </span>
{:else if mark === "open"}
    <span class="mark open-play" title={ANSWER_MARK_WORDS.open}>
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
            <circle cx="12" cy="12" r="3" />
        </svg>
    </span>
{:else if mark === "ready"}
    <span class="mark ready" title={ANSWER_MARK_WORDS.ready}>
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="3"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <path d="M5 12.5l4.5 4.5L19 7" />
        </svg>
    </span>
{:else if mark === "unready"}
    <span class="mark waits" title={ANSWER_MARK_WORDS.unready}>
        <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
    </span>
{:else if mark === "unanswered"}
    <span class="mark unanswered" title={ANSWER_MARK_WORDS.unanswered}>
        <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
    </span>
{/if}
