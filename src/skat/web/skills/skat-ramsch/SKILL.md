---
name: skat-ramsch
description: "At a Skat table: load it when your ask names a Ramsch tool; read it for the rules of a Ramsch."
metadata:
  load: on-request
  tools: ramsch_take_skat ramsch_put_back_cards ramsch_push_skat ramsch_declare_grand_hand
---

# The stage before a Ramsch

A table whose Ramsch rule pushes the skat asks each seat in turn what to do with it. Loading this skill gives you the tools below; each tool's own description says what it does.

- `ramsch_take_skat` takes the skat into your hand, after which `ramsch_put_back_cards` returns two cards as the new skat; the ask gives them as `put_back_cards`.
- `ramsch_push_skat` passes the skat on unseen to the next seat.
- `ramsch_declare_grand_hand` declares a Grand Hand instead of the Ramsch, where the ask names it.

# The Ramsch (table option `ramsch`)

Without the option the hand all three pass is passed in. The `occasion` says when a Ramsch is played: `passed-in` (instead of passing in), `bock-rounds` (a round of three Ramsch games, no auction, after each Bock round) or `passed-in-and-bock-rounds` (both).

- Order and play: the Grand's order, every player for himself, forehand leads, no declarer. The skat's card points count for the taker of the last trick (`scoring` `skat-to-loser`: for each player with the most trick points).
- Reckoning: the player with the most card points loses and pays that many points, times the multiplier of pushes and Bock (`scoring`: `points`, `points-by-ten` divides by ten, `skat-to-loser` as above); players tied for most all pay. With `jungfrau` `doubles-loser` (else `off`) the payment is doubled when a player took no trick. With `durchmarsch` (`off`, `wins-120` or `wins-120-flat`) a player taking all ten tricks gains 120 and nobody pays; `wins-120-flat` leaves that gain unmultiplied by pushes and Bock.
- Pushing (`pushing`, null when off): before the first card each player in turn, forehand first, either takes the skat and puts two cards back unseen by the others (`rule` `jacks-stay`: no jack may go back; `jacks-may-go`: it may) or pushes the skat on unseen. Each unseen push doubles the Ramsch's score unless the `rule` is `no-doubling`. With `grand_hand` `allowed` (else `off`) a player may declare Grand Hand instead, before looking at the skat; the Grand Hand is then played at 18 as a normal game.
