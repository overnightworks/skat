---
name: skat-scoring
description: "At a Skat table: read it for a game's value and score in full, Kontra and Re, Bock and what each table option means."
metadata:
  load: on-request
---

# Value, score and the table's options

The core rules, `skat-rules`, give the short form; this is the detail. No tool belongs to it.

## Levels a declarer declares

- Hand: the skat stays unseen. It makes a Hand game and allows announcing Schneider or Schwarz.
- Schneider announced / Schwarz announced: the declarer undertakes to win with the opponents at 30 points or fewer (Schneider), or without a trick (Schwarz). Announcing Schwarz includes Schneider. Null has no announcements.
- Ouvert: the declarer plays with his cards open on the table. An open suit or Grand game is a Hand game announced Schwarz. Null ouvert may also be declared after taking the skat.

## Winning

- Suit and Grand: the declarer wins with 61 or more card points in his tricks plus the skat (the two cards he put back count for him). The opponents have Schneider when the declarer has 30 or fewer points, Schwarz when he took no trick; the declarer has Schneider when the opponents have 30 or fewer.
- A game announced Schneider or Schwarz that is not reached is lost, even with 61 points; a game announced Schwarz ends the moment the opponents take a trick.
- Null: the declarer wins by taking no trick; his first trick ends the game, lost.

## Game value

Suit and Grand: value = base value times (matadors + levels). Base values: Karo 9, Herz 10, Pik 11, Kreuz 12, Grand 24.

- Matadors: counted over the declarer's ten cards plus the skat. "With n": he holds the top trumps in unbroken order from the Kreuz jack; "without n": he lacks them in unbroken order from the top. Grand counts only the jacks (up to 4), a suit game the jacks and the suit (up to 11).
- Levels, each adds 1: the game itself, Hand, Schneider reached, Schneider announced, Schwarz reached, Schwarz announced, Ouvert. A Schneider or Schwarz counts whichever side suffered it; an announced level also counts as reached.
- Null has fixed values: 23, Hand 35, Ouvert 46, Hand Ouvert 59.

A won game scores its value plus 50. A lost game scores minus twice its value and minus 50; each opponent gets 40. A game whose value falls short of the bid (overbid) is lost; it is valued at the lowest multiple of its base value that reaches the bid, or for Null the cheapest suit or Grand game that reaches it.

## Kontra and Re (table option `kontra`)

Words after the auction, while the declarer plays: Kontra by an opponent, Re by the declarer in answer; with the table's reach up to Hirsch, Supra by the opponent who said Kontra and Hirsch by the declarer. Each word doubles: Kontra 2, Re 4, Supra 8, Hirsch 16. The list score of the game is multiplied by the last word's factor; the game value, as the overbid check reads it, is not. `reach` is `kontra-re` (two words), `kontra-re-standings` (two words, and the 50 and the 40 double too) or `up-to-hirsch` (four words). `sayer` says whether any opponent may say Kontra (`any-opponent`) or only one who bid or held (`bidders-only`); `deadline` says whether a word may be said until its speaker plays his next card (`own-card`) or only before the first card of the game, where the first lead then waits for the answers (`first-card`). A table without `kontra` plays none of this.

## Bock (table option `bock`)

A table with Bock deals Bock rounds of three games, in which the list score is doubled (the value, the 50 and the 40 are not). The table's `triggers` start a round: `sixty-sixty` (the declarer ends on exactly 60), `won-grand-hand`, `lost-after-kontra`, `re`, `passed-in`, `schneider`, `schwarz` and `total-ending-in-00` (a total ends on a full hundred). Meeting several triggers in one hand starts one round. `overlap` decides what a trigger does while Bock games are pending: `append` adds the round after them, `multiply` runs the rounds side by side and the factor is 2 to the number of rounds, `ignore` starts none. The table answer's `bock` shows the games left and the factor.

## The table's other options

A `kontra`, `bock` or `ramsch` of null is off. `ramsch` (the Ramsch rules are in `skat-ramsch`) and `give_up` (in `skat-endings`) are read there. `show_running_points` only shows everyone the card points taken so far.
