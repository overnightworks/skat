<script lang="ts">
    import { closeOnEscape } from "#lib/closeOnEscape.ts";
    import { words } from "#lib/words.ts";
    import type { SitQuestion } from "./scene.ts";

    // The question before a sit while a hand runs: its two answers, which a look draws as it likes. The class names
    // are the look's hooks.
    const { question, onsit, ondecline }: { question: SitQuestion; onsit: () => void; ondecline: () => void } =
        $props();
</script>

<div class="sit-scrim" aria-hidden="true"></div>
<div
    class="sit-question"
    role="dialog"
    aria-modal="true"
    aria-label={words["table.sitQuestion"]}
    {@attach closeOnEscape(ondecline)}
>
    <h3>{words["table.sitQuestion"]}</h3>
    <p>{question.line}</p>
    <div class="answers">
        <button type="button" class="yes" onclick={onsit}>{words["table.sitDown"]}</button>
        <button type="button" class="no" onclick={ondecline}>{words["table.sitQuestionCancel"]}</button>
    </div>
</div>
