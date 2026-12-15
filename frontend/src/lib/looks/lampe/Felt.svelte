<script lang="ts">
    import { marks } from "#lib/table/anchors.ts";
</script>

<!-- The table seen from a little above: one tilted plane that holds the wooden rim and the felt. The whole table is
     marked as what a jolt shakes and as a backdrop, which a call cuts the window of an own portrait out of where it lies
     over the table, and the felt as where a throw lands. -->
<div class="plane-wrap" aria-hidden="true" {@attach marks({ role: "table" })} {@attach marks({ role: "backdrop" })}>
    <div class="plane">
        <div class="wood"></div>
        <div class="felt" {@attach marks({ role: "felt" })}></div>
    </div>
</div>
