---
name: skat-endings
description: "At a Skat table: load it to end the running game early or answer a seat that does, to vote on aborting the hand, or to nudge a seat the table waits for."
metadata:
  load: on-request
  tools: nudge_seat give_up_game shorten_game play_open throw_down_cards agree_to_give_up decline_give_up agree_to_abort_hand refuse_to_abort_hand
---

# Ending a game or a hand early

Loading this skill gives you the tools below; each tool's own description says what it does and when the table allows it.

- Your ask names `agree_to_give_up` and `decline_give_up` when another seat gives up, offers to, shortens the game or plays open: answer with one of them.
- `give_up_game` and `throw_down_cards` end the game for your side; `shorten_game` asks both opponents to end it as the declarer; `play_open` shows as an opponent that the declarer can take no further trick. None of them can be undone once answered, so use one only when you mean to stop.
- `agree_to_abort_hand` and `refuse_to_abort_hand` vote on aborting the running hand while a chair is open. No ask names them; load this skill when you see the proposal in the table's lines or want to propose it.
- `nudge_seat` asks a seat the table is waiting for to act; no ask names it, and `read_table` shows on that chair `nudge` with its `nudges` and `may_nudge` (null on a chair the table does not wait for).

## How a game ends early (table option `give_up`)

- Give up (declarer): the game is lost, with the announced levels counting. He may give up freely while he still holds nine or ten cards, later only with an opponent's yes; table option `give_up.any_time` lets him at any time. A game his tricks and the skat already win ends as won.
- Give up (opponent): the game ends at once for both opponents, valued by its declaration and bid; table option `give_up.partner_agrees` asks his partner's yes first.
- Give up (opponent) with table option `give_up.refusing_costs_schneider`: a give-up that binds both opponents becomes an offer to the declarer, as the ask's `give_up_offer` with the level its `refusal_demands` names, one step above the one in force in the order none, `schneider`, `schwarz`. `agree_to_give_up` ends the game as the give-up does; `decline_give_up` plays on, and from then on the game is won only at that level and valued as if announced (without Hand in a game not played from hand), whatever ends it. A later give-up is an offer again. With `schwarz` announced or demanded, or the next level out of reach, the give-up ends the game as without the option.
- Shorten (declarer): he asks both opponents to end the game now, optionally demanding Schneider or Schwarz; both must say yes; one no plays on with his remaining cards open.
- Play open (opponent): he shows the declarer can take no further trick; the rest of the tricks count for the opponents. If that is not so, the declarer is asked.
- Throw down: a side throws its cards down; it keeps its completed tricks and the rest counts for the other side.
