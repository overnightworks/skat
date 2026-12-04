<script lang="ts">
    import { marks } from "#lib/table/anchors.ts";
</script>

<!-- The table seen from a little above: one tilted plane that holds the wooden rim and the felt. The whole table is
     marked as what a jolt shakes, and the felt as where a throw lands. -->
<div class="plane-wrap" aria-hidden="true" {@attach marks({ role: "table" })}>
    <div class="plane">
        <div class="wood"></div>
        <div class="felt" {@attach marks({ role: "felt" })}></div>
    </div>
</div>
