# The pattern: a place, a limit and a joint for every part

Matt, 2026-12-28: *"The structure of the parts to make a whole."* He chose to arrange Concordance's parts
in the order of the tabernacle.

This page settles the order a visitor meets. It does not redraw the inner machine: that is
[THE_WATCH.md](THE_WATCH.md) and [ASSEMBLY.md](ASSEMBLY.md). Names are the ones locked in
[TERMS.md](TERMS.md), and the pages inside each door are listed in `src/concordance/doors.py`.

## Rules

1. **Order, not locks.** There is one line inward, and every page on it stays open to everyone.
2. **The center is received.** The Scripture text is served as its edition has it. Nothing we made stands there.
3. **Nothing speaks for God.** No page or tool presents itself as asking Him or answering for Him.
4. **Every part has a place, or it stays outside.** A new page names its place, its limit and its joint here first.
5. **The pattern is borrowed.** `site/way.html` shows it in 3D and says so. The site does not claim to be a
   tabernacle, no part is renamed after a furnishing, and no count is made to match a cubit.

## The line inward

| Order | Part | Place | What it does | Its limit |
|---|---|---|---|---|
| 1 | .com front page | Gate | Lets anyone in, in plain words | Hides nothing about where the way leads |
| 2 | Check | Basin | Shows a person their own claim, recomputed | Arithmetic and formulas only; never says a right number is safe, lawful or wise |
| 3 | Find, and the study helps in Word | Lampstand | Puts light on the text: cards, word studies, maps, timelines | Always names its source; never guesses |
| 4 | The Bible reader and Listen | Table | Sets the passage out, to read or to hear | Adds nothing to the words |
| 5 | The Scripture text | Ark | The reason for the rest | Never altered, scored or ranked |

## Beside the line

| Part | Place | What it does | Its limit |
|---|---|---|---|
| Walk | The way in | One next step inward from wherever a person stands | One step, never a menu; a cry for help gets real people first |
| Keep | Side rooms | Holds what a person chose to save | Theirs alone; leans on the house and is not cut into it |
| Engine | The one standard weight | Measures every claim the same way on every page | One engine; no second copy with its own answers |
| Receipts | The counted account | Lets a stranger re-check what was done | Shows a check survived, not that a claim is true |
| The Sky | Screen at the tent door | Opens .org | Leads on to a passage |
| Fellowship, the Steward, the daily report | The camp around it | People who tend the work and review what waits | Serve the house; do not stand in its center |
| .tv, the Other work page | Outside the court | Holds what answers other questions | Comes in only by rule 4 |

## The village around it

Matt, 2026-12-28: *"Establish the village around it."* Israel camped on all four sides with the tent in the middle
(Numbers 2). The 18 servants of `src/concordance/faces.py` camp the same way. Which servant stands on which side is
our own arrangement, by the kind of help each gives, and does not match any tribe.

| Side | Servants | Why there |
|---|---|---|
| Nearest the tent | Pastor, Scholar, Bard | They work from Scripture, as the Levites camped closest (Numbers 1:53) |
| East, by the gate: care | Social Worker, Counselor, Physician, Nutritionist | A person in need meets them first |
| South: learning | Tutor, Coach, Professor, Theorist | They teach until they are not needed |
| West: making | Engineer, Builder, Gardener, Artisan | Work of the hands |
| North: household | Bookkeeper, Planner, Counsel | Costs, plans and documents |

Limit: each is a helper built by people. None is God, and none speaks for Him.

## Left empty on purpose

| Place | Why no part goes there |
|---|---|
| Altar | Sacrifice. Hebrews 9:12: once for all |
| Incense altar | Prayer. A page may leave room for it and may not do it for someone |
| Mercy seat | Exodus 25:22: "There I will meet with you." Rule 3 |

## The joints

A joint is what one part hands to the next. Two kinds exist today. Every door tool's answer ends with one next
step (`house()` in `src/concordance/doors.py`), and some pages carry a link or a button.

| From | To | What is handed over | In the tools | On the pages |
|---|---|---|---|---|
| Gate | Word | The way inward | n/a | **Missing**: the front page links the Sky, About, Contact, For agents and helplines |
| Check | Find | A looked-up fact, or a want when the library is empty | Yes | Not traced |
| Check | Walk | A claim no verifier fits | Yes | Not traced |
| Check | Word | The passage a checked claim is about | **Missing** | **Missing** |
| Check | Keep | The check, to re-open later | **Missing** | Yes, on `checkit.html` |
| Find | Check | A value, to state as a claim | Yes | Not traced |
| Find | Walk | A search that found nothing | Yes | Not traced |
| Find | Word | The passage a card rests on | **Missing** | Not traced |
| The Sky, the Land | Word | The verse of the stop or place | n/a | Yes |
| Walk | Word | The anchor passage | Yes | Not traced |
| Walk | Check | A claim found in the situation | Yes | Not traced |
| Walk | Keep | A deck to open | Yes | Not traced |
| Word | Check | The numbers in the passage | **Missing** | Yes, on `bible.html` |
| Word | Keep | The passage | **Missing** | Yes, on `bible.html` |
| Word | The Land, the Sky, the village | What each holds at this passage | **Missing** | Yes, on `bible.html` |
| Keep | Word | A kept passage, to read again | **Missing** | Yes, from `profile.html` |

In the tools, only Walk's `ask` hands anyone to the Word from another door, and the Word's own next steps never
leave it. The pages do better than the tools here.

"Not traced" means nobody has followed that page by hand yet. It is not a claim that the joint is missing.

## What does not match yet

Each of these is a change to the site, and each waits for Matt's yes.

1. **The gate has no way inward.** Add one link from the .com front page to the Word.
2. **The menus run in two orders.** `site/shell.js` has Check, Find, Walk, Keep, Word on .com and Word, Walk, Check,
   Find, Keep on .org. The pattern gives Check, Find, Word, then Walk and Keep. The .org menu leads with the Word on
   purpose, so changing it is a real choice and not a tidy-up.
3. **The missing joints above.** Find to Word and Check to Word matter most, since they are what turn a person inward.

## The inspection

When a change lands, read the built site against this page, part by part (Exodus 39:43: "they had done it as the
LORD had commanded"). Correct whichever is wrong, and say which.

Traced 2026-12-28 from the code at 536d069 and the live front page. Scripture is the World English Bible.
