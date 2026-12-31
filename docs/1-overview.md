# Battle Frontier Start: overview for players

## What it is

In Pokémon Emerald, the Battle Frontier is the post-game area: seven facilities with their own rules (the Battle Tower, Factory, Dome, Palace, Arena, Pike and Pyramid). Getting there normally means finishing the whole story, then breeding and training a competitive team, which takes dozens of hours.

Battle Frontier Start skips all of that. A new game drops you at the Battle Frontier with a ready team, a PC full of more teams, and the tools to see what's going on in each battle. It's for people who want to play the Frontier itself.

## Starting a game

1. The title screen reads EMERALD with BATTLE FRONTIER underneath.
2. Choose NEW GAME. There's no Professor Birch speech: you pick boy or girl and a name right away.
3. A short guide explains the hack. You can reread it any time from OPTION > GUIDE.
4. Pick a **settings preset**:
   - **VANILLA**: Emerald's own settings, with this hack's extra features turned off.
   - **VANILLA+**: the hack's features on, FAST text. This is the default.
   - **MODERN**: everything on, plus INSTANT text, battles at 2x speed, SET battle style (no free switch after a knockout, as in newer games) and your win streak kept if you quit without saving.
5. Pick a **fighting style**: Recommended, Offense, Stall, Speed Control, Trick Room, Rain, Sun or Sand. You get that team at level 50 and appear in the middle of the Battle Frontier.

You already have all eight badges, the National Pokédex, running shoes, a bag of useful items (berries, TMs, HMs, Master Balls, Rare Candies, vitamins, Max Repels) and every facility open.

## Your PC

The PC starts with 14 boxes of Pokémon:

- One box per fighting style (Offense, Stall, Balanced, Speed Control, Trick Room, Rain, Sun, Sand), each with the team at level 50 and again at level 100.
- The legendaries, at level 50 and at level 100.
- The Battle Tower fighters and sample teams from the "Conquer the Tower" guide, at both levels. They're shiny, with their Hidden Power types already set.

Every Pokémon in the PC has you as its original trainer, so it obeys you and counts as yours.

## In battle

- **L+R** opens an info screen showing every Pokémon on both sides: IVs, EVs, nature, stats, stat changes, ability, held item, HP, status and moves. Press A to switch to a damage view: for each of your moves, the range of damage it would do to the opponent you pick (SELECT picks another target). B goes back to the battle. Nothing about the battle changes while you look.
- **Damage preview:** when you highlight a move, the target's HP bar flickers between its current HP and what it would have left after the hit. The empty part is damage the move always does; the pale part depends on the random damage roll.
- **Battle speed:** OPTION > BATTLE SPEED plays Battle Frontier battles at 2x or 3x. That includes the screen wipe into the battle (and the Frontier Brains' face-off) and the background sliding in. You still see every animation and message, just sooner. The battle itself is the same: the same moves hit, miss and crit as at 1x.
- **Hold R to speed up:** hold R during a Frontier battle to speed it up just while you hold it, and let go to return to your usual speed. OPTION > R BOOST picks 2x or 3x (3x unless you change it). A small HOLD R tab in the bottom corner of the message box shows the speed you'll get, and turns red while R is down. It's hidden at menus and whenever R wouldn't make the battle faster. With BUTTON MODE L=A, let go of R before choosing with L, because R held plus L opens the battle info screen.
  - Menus stay at normal speed, so picking a move feels the same. So do music, cries and other sounds, and the game still waits for a cry to finish. A battle at 2x takes a bit under two thirds of the time, and at 3x about half.
  - A move that repeats a sound, like Magnitude, repeats it faster, in time with the animation. A long sound may be cut off at its end, because the game waits only so long for it once the animation is over. A few screen-bending effects run at 1x.
  - Expect a little more stutter than at 1x, mostly at 3x: a few frames per battle are held for 1/60 of a second longer.
  - Recorded battles and link battles always run at 1x.
- At the **Battle Factory**, L+R also works on the screens where you rent and swap Pokémon.

L+R doesn't work in link battles or recorded battles.

## Changing Pokémon

Choose **EDIT** on a Pokémon in the party menu or the PC to change anything about it: species, nickname, level, nature, ability, gender, shininess, held item, Poké Ball, IVs, EVs, friendship, Hidden Power type, moves and PP Ups. L/R move to the next Pokémon, START saves and B leaves. EDIT isn't offered in the Battle Pyramid and Battle Pike, where you can't normally change your team.

The **move tutors' house** (Battle Frontier) teaches its moves for free and also has a move relearner and a move deleter.

## OPTION menu

Every change the hack makes to how the game plays can be switched back:

| Option | What it does |
|---|---|
| TEXT SPEED | Adds INSTANT (whole text box at once) |
| BATTLE SPEED | Battle Frontier battles at 1x (the original), 2x or 3x |
| R BOOST | The speed while R is held in a Frontier battle: 2x or 3x |
| DMG PREVIEW | Damage preview on the HP bars |
| INFO START | Whether the L+R screen opens on the foe's side or yours |
| L+R INFO | The L+R info screen itself |
| EDIT MENU | EDIT in the party menu and PC |
| FREE TUTORS | OFF makes the Frontier tutors charge Battle Points, as in the original |
| FACTORY IVS | VANILLA brings back the original Battle Factory bug (opponent strength based on your Battle Tower streak instead of your Factory streak) |
| FACTORY GLITCH | VANILLA brings back another original Battle Factory bug: around the ninth round in a row, rentals and opponents get random IVs instead of perfect ones, and the last opponent can have 0 in every IV |
| KEEP STREAK | Keep your win streak if you turn the game off mid-challenge without saving |
| GUIDE | Shows the overview again |

## Other things to know

- v1.50 fixes nine small bugs, and saves carry over. New games get every shiny Pokémon in the PC as shiny, with its intended gender. In an older save, a Pokémon that came out wrong can be repaired with EDIT: change SHINY or GENDER.
- v1.49 adds battle speed (1x, 2x, 3x), hold R to speed up, and faster battle openings. Saves from v1.48 carry over.
- v1.47 and v1.48 change nothing you'll see in the game. It updates the code underneath to the latest version of the community project the hack is built on, and builds the game with a newer compiler, the same way every time, so each version is checked automatically before it's released.

- R + START on the map opens a debug menu (warping, items, flags and more).
- The hack needs a new game. Loading an old Emerald save won't give you the Frontier start.

## How it's tested

The hack comes with a set of automatic checks. A computer plays the game by itself in an emulator with no screen: it starts new games, goes through the OPTION menu, edits Pokémon, opens the L+R screen in battle, plays in all seven facilities and loads saves from older versions. After each step it looks into the game's memory to see whether the right thing happened. What it can't judge is how the game looks and sounds, so people playing it still find things it never will.

You don't need any of this to play. If you want to run it, or change the hack yourself, start with the [regression suite's page](../tools/regress/README.md).
