<script lang="ts">
    import { marks } from "#lib/table/anchors.ts";

    // The room behind the table: the wall and the cone of the lamp's light. It paints the look's whole opaque ground, so
    // a call cuts its windows out of it, at the portraits that show its video.
</script>

<div class="room" aria-hidden="true" {@attach marks({ role: "backdrop" })}>
    <div class="wall"></div>
    <div class="cone"></div>
</div>
