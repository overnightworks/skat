---
name: skat-rules
description: "The rules of Skat as this app plays them: card order, trumps and following suit per game, bidding, game values, Schneider, Schwarz, Hand, Ouvert, Null, Kontra and Re, Bock and Ramsch. Read it once before your first game at a Skat table; it is facts of the rules, no strategy."
---

# Skat as this app plays it

Three players, 32 cards, ten cards each and two cards, the skat, face down. The seats are forehand, middlehand and rearhand; play and the turn go in that order, forehand leads the first trick. Your table's options (below) change some rules: find them in the table answer's `options`, where a `kontra`, `bock` or `ramsch` of null is off; `show_running_points` only shows everyone the card points taken so far. Every ask lists the legal choices of your turn (`legal_cards`, `put_back_cards`, `next_bid`, the `tools` that answer it); pick from those. An ask that names `skills` holds tools you load first.

## Cards

Card points: ace 11, ten 10, king 4, queen 3, jack 2, others 0; 120 in all.

- Suit games and Grand: the four jacks are trump, highest first Kreuz, Pik, Herz, Karo. In a suit game the cards of the named suit follow them as trump: ace, ten, king, queen, nine, eight, seven. A Grand has only the jacks as trump. Each other suit ranks ace, ten, king, queen, nine, eight, seven.
- Null: no trump and no card points; every suit ranks ace, king, queen, jack, ten, nine, eight, seven.
- Following: you must follow the suit led, where a trump led means a trump (in suit games and Grand a jack is a trump, not a card of its printed suit). Without that suit you may play any card. The highest trump takes the trick, else the highest card of the suit led; the taker leads next.

## Auction

A bid is a game value from the bid ladder (18, 20, 22, 23, 24, 27, 30, ...: every value a game can reach), above the standing bid; the ask gives `next_bid`.

1. Middlehand bids to forehand. Forehand holds (keeps up the standing bid) or passes; after a hold middlehand bids higher or passes. Whoever passes is out.
2. The one left then answers rearhand, who bids to him in the same way.
3. The one left after both rounds is the declarer at the standing bid. If nobody bid, forehand may play at 18 ("Spielen") or pass.
4. If all three pass, the hand is passed in: no game is played and the deal moves on; a table whose Ramsch `occasion` is `passed-in` or `passed-in-and-bock-rounds` plays a Ramsch instead (below).

A bid promises a game worth at least that value.

## Declaring

The declarer either plays Hand, declaring without looking at the skat, or takes the skat, puts back any two of the twelve cards (they count for his points) and then declares. Declared are the game (Karo, Herz, Pik, Kreuz, Grand or Null) and its levels. Hand, Schneider, Schwarz and an open suit or Grand game can only be declared without taking the skat.

- Hand: the skat stays unseen. It makes a Hand game and allows announcing Schneider or Schwarz.
- Schneider announced / Schwarz announced: the declarer undertakes to win with the opponents at 30 points or fewer (Schneider), or without a trick (Schwarz). Announcing Schwarz includes Schneider. Null has no announcements.
- Ouvert: the declarer plays with his cards open on the table. An open suit or Grand game is a Hand game announced Schwarz. Null ouvert may also be declared after taking the skat.

## Winning

- Suit and Grand: the declarer wins with 61 or more card points in his tricks plus the skat (the two cards he put back count for him). The opponents have Schneider when the declarer has 30 or fewer points, Schwarz when he took no trick; the declarer has Schneider when the opponents have 30 or fewer.
- A game announced Schneider or Schwarz that is not reached is lost, even with 61 points; a game announced Schwarz ends the moment the opponents take a trick.
- Null: the declarer wins by taking no trick; his first trick ends the game, lost.

## Game value

Suit and Grand: value = base value times (matadors + levels). Base values: Karo 9, Herz 10, Pik 11, Kreuz 12, Grand 24.

- Matadors: counted over the declarer's ten cards plus the skat. "With n": he holds the top trumps in unbroken order from the Kreuz jack; "without n": he lacks them in unbroken order from the top. The trump order is the one above; Grand counts only the jacks (up to 4), a suit game the jacks and the suit (up to 11).
- Levels, each adds 1: the game itself, Hand, Schneider reached, Schneider announced, Schwarz reached, Schwarz announced, Ouvert. A Schneider or Schwarz counts whichever side suffered it; an announced level also counts as reached.
- Null has fixed values: 23, Hand 35, Ouvert 46, Hand Ouvert 59.

A won game scores its value plus 50. A lost game scores minus twice its value and minus 50; each opponent gets 40. A game whose value falls short of the bid (overbid) is lost; it is valued at the lowest multiple of its base value that reaches the bid, or for Null the cheapest suit or Grand game that reaches it.

## Kontra and Re (table option `kontra`)

Words after the auction, while the declarer plays: Kontra by an opponent, Re by the declarer in answer; with the table's reach up to Hirsch, Supra by the opponent who said Kontra and Hirsch by the declarer. Each word doubles: Kontra 2, Re 4, Supra 8, Hirsch 16. The list score of the game is multiplied by the last word's factor; the game value, as the overbid check reads it, is not. `reach` is `kontra-re` (two words), `kontra-re-standings` (two words, and the 50 and the 40 double too) or `up-to-hirsch` (four words). `sayer` says whether any opponent may say Kontra (`any-opponent`) or only one who bid or held (`bidders-only`); `deadline` says whether a word may be said until its speaker plays his next card (`own-card`) or only before the first card of the game, where the first lead then waits for the answers (`first-card`). A table without `kontra` plays none of this.

## Bock (table option `bock`)

A table with Bock deals Bock rounds of three games, in which the list score is doubled (the value, the 50 and the 40 are not). The table's `triggers` start a round: `sixty-sixty` (the declarer ends on exactly 60), `won-grand-hand`, `lost-after-kontra`, `re`, `passed-in`, `schneider`, `schwarz` and `total-ending-in-00` (a total ends on a full hundred). Meeting several triggers in one hand starts one round. `overlap` decides what a trigger does while Bock games are pending: `append` adds the round after them, `multiply` runs the rounds side by side and the factor is 2 to the number of rounds, `ignore` starts none. The table answer's `bock` shows the games left and the factor.

## Ramsch (table option `ramsch`)

Without the option the hand all three pass is passed in. The `occasion` says when a Ramsch is played: `passed-in` (instead of passing in), `bock-rounds` (a round of three Ramsch games, no auction, after each Bock round) or `passed-in-and-bock-rounds` (both).

- Order and play: the Grand's order, every player for himself, forehand leads, no declarer. The skat's card points count for the taker of the last trick (`scoring` `skat-to-loser`: for each player with the most trick points).
- Reckoning: the player with the most card points loses and pays that many points, times the multiplier of pushes and Bock (`scoring`: `points`, `points-by-ten` divides by ten, `skat-to-loser` as above); players tied for most all pay. With `jungfrau` `doubles-loser` (else `off`) the payment is doubled when a player took no trick. With `durchmarsch` (`off`, `wins-120` or `wins-120-flat`) a player taking all ten tricks gains 120 and nobody pays; `wins-120-flat` leaves that gain unmultiplied by pushes and Bock.
- Pushing (`pushing`, null when off): before the first card each player in turn, forehand first, either takes the skat and puts two cards back unseen by the others (`rule` `jacks-stay`: no jack may go back; `jacks-may-go`: it may) or pushes the skat on unseen. Each unseen push doubles the Ramsch's score unless the `rule` is `no-doubling`. With `grand_hand` `allowed` (else `off`) a player may declare Grand Hand instead, before looking at the skat; the Grand Hand is then played at 18 as a normal game.

## Ending a game early

- Give up (declarer): the game is lost, with the announced levels counting. He may give up freely while he still holds nine or ten cards, later only with an opponent's yes; table option `give_up.any_time` lets him at any time. A game his tricks and the skat already win ends as won.
- Give up (opponent): the game ends at once for both opponents, valued by its declaration and bid; table option `give_up.partner_agrees` asks his partner's yes first.
- Give up (opponent) with table option `give_up.refusing_costs_schneider`: a give-up that binds both opponents becomes an offer to the declarer, as the ask's `give_up_offer` with the level its `refusal_demands` names, one step above the one in force in the order none, `schneider`, `schwarz`. `agree_to_give_up` ends the game as the give-up does; `decline_give_up` plays on, and from then on the game is won only at that level and valued as if announced (without Hand in a game not played from hand), whatever ends it. A later give-up is an offer again. With `schwarz` announced or demanded, or the next level out of reach, the give-up ends the game as without the option.
- Shorten (declarer): he asks both opponents to end the game now, optionally demanding Schneider or Schwarz; both must say yes; one no plays on with his remaining cards open.
- Play open (opponent): he shows the declarer can take no further trick; the rest of the tricks count for the opponents. If that is not so, the declarer is asked.
- Throw down: a side throws its cards down; it keeps its completed tricks and the rest counts for the other side.
