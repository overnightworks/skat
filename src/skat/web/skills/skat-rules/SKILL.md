---
name: skat-rules
description: "The rules of Skat you need to bid, declare and play at a Skat table; facts, no strategy."
---

# Skat as this app plays it

Three players, 32 cards: ten each and two face down, the skat. The seats are forehand, middlehand and rearhand; play goes in that order and forehand leads the first trick.

## Your asks

Each ask names the `tools` that answer it and what they choose from (`legal_cards`, `put_back_cards`, `next_bid`, `declaring`); pick from those and send the ask's `version`. An ask that names `skills` holds tools you load first. A card ask also holds `own_cards`, your whole remaining hand, and `game`: the declarer's seat and the declaration, or `ramsch`. Read the table only when you have lost track.

## Cards

Card points: ace 11, ten 10, king 4, queen 3, jack 2, others 0; 120 in all.

- Suit games and Grand: the four jacks are the highest trumps, in the order Kreuz, Pik, Herz, Karo. In a suit game the named suit follows them as trump: ace, ten, king, queen, nine, eight, seven; a Grand has only the jacks. Every other suit ranks ace, ten, king, queen, nine, eight, seven.
- Null: no trump and no card points; every suit ranks ace, king, queen, jack, ten, nine, eight, seven.
- You must follow the suit led, and a trump led asks for a trump; outside Null a jack is a trump, not a card of its printed suit. Without the suit you may play any card. The highest trump takes the trick, else the highest card of the suit led; the taker leads next.

## Auction

A bid is a game value (18, 20, 22, 23, 24, 27, 30, ...) above the standing bid, and promises a game worth at least that much. Middlehand bids to forehand, who holds (keeps up the standing bid) or passes; after a hold middlehand bids higher or passes. Whoever passes is out; then rearhand bids to the one left in the same way, who holds or passes. The last one left is the declarer, at the standing bid. If nobody bid, forehand may play at 18 or pass. If all pass, no game is played and the deal moves on, or a Ramsch is played where the table plays one.

## Declaring

The declarer plays Hand, with the skat unseen, or takes the skat and puts two cards back, which count for him. Then he declares Karo, Herz, Pik, Kreuz, Grand or Null. Only a Hand game can announce Schneider or Schwarz or play a suit game or Grand open; Null may be open either way. The ask's `declaring` names what you may declare.

## Winning and value

- Suit and Grand: the declarer wins with 61 or more card points in his tricks and the skat. A side with 30 or fewer is Schneider, one without a trick Schwarz. An announced level that is not reached loses the game.
- Null: the declarer wins by taking no trick.
- Value = base value times (matadors + levels). Base values: Karo 9, Herz 10, Pik 11, Kreuz 12, Grand 24. Matadors: the top trumps you hold in unbroken order from the Kreuz jack, or lack in unbroken order from it, counted with the skat. Levels, 1 each: the game, Hand, Schneider, Schneider announced, Schwarz, Schwarz announced, Ouvert. Null is worth 23, Hand 35, Ouvert 46, Hand Ouvert 59.
- A won game scores its value plus 50, a lost one minus twice its value and minus 50. A game worth less than your bid is lost.

## Where a table differs

read_table's `options` say what a table plays beyond the official rules; an ask already offers only what the table allows. With Kontra an ask names the `word` you may say, and each word doubles the score; in a Bock game the score doubles; a Ramsch has no declarer, plays in the Grand's order, and the most card points lose. Read `skat-scoring` for values, Kontra, Bock and the options in full, `skat-ramsch` for a Ramsch and `skat-endings` for ending a game early, when the case comes up.
