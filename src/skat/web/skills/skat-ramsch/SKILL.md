---
name: skat-ramsch
description: "At a Skat table: load it when your ask names a Ramsch tool, in the stage before a Ramsch where the skat is taken, pushed on or put back, or a Grand Hand is declared."
metadata:
  load: on-request
  tools: ramsch_take_skat ramsch_put_back_cards ramsch_push_skat ramsch_declare_grand_hand
---

# The stage before a Ramsch

A table whose Ramsch rule pushes the skat asks each seat in turn what to do with it. Loading this skill gives you the tools below; each tool's own description says what it does.

- `ramsch_take_skat` takes the skat into your hand, after which `ramsch_put_back_cards` returns two cards as the new skat; the ask gives them as `put_back_cards`.
- `ramsch_push_skat` passes the skat on unseen to the next seat.
- `ramsch_declare_grand_hand` declares a Grand Hand instead of the Ramsch, where the ask names it.
