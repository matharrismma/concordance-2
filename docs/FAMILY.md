# The family tree

`site/family.html` + `site/family.js` · `src/concordance/family.py` (the rule, the requests, the views) ·
`src/concordance/family_formats.py` (GEDCOM and JSON) · `web/routes/family.py` · `tests/test_family.py`

## The rule, and where it is held

A parent and child link is in the tree only when a record states the relationship and somebody has said how the names,
ages and places identify these people. `family.link_problems` is the one place that decides. A link needs a source that
can state a relationship (not an index entry, not someone else's tree), its exact words, a link to the record or where it
is held, and the identification. `status_of` asks this again at every read; only who accepted the link is stored.

`family.link_warnings` is what a machine can notice but not decide: the words hold no relationship word, or do not name the
two people; the ages do not fit; a third parent. A reviewer must say they looked before accepting.

The one exception is the owner's own: the starting person may state their parents and grandparents first-hand. It is
labelled "Known first-hand", never as a record.

## The lattice

`family.lattice` reads descent as strands and not as one branching line. Each person is one point; lines cross, and rejoin
where two of them reach the same ancestor. Four rules: the Y from father to son; mitochondrial from a mother to all her
children; the X to a son from his mother only, to a daughter from both; the rest half from each parent, so the average
share is one half per step, added over every path. Only a parent by birth (`by`) is followed. It also says where the two
single-file strands stop and whether leads wait there. Leads can be shown, as broken lines. It is worked out from the
links; no DNA is held, asked for or compared. Members only: a strand would tell a stranger the sex of a living person.

## The obituary index

`GET /family/obituaries` (`obituaries.py`) searches the Chattanooga Public Library's index of obituaries, open data from the
[City of Chattanooga](https://data.chattanooga.gov/datasets/c39d009d151c479ab70671c5ddfe890f/about): a name, a husband or
wife, a date, a paper and a page. It points to the notice and is not the notice, so a result is kept as a lead and
never proves a link. Download the CSV and run `python tools/build_obituaries.py <file>` with `CONCORDANCE_DATA_DIR` set; it
makes `data/obituaries.db`. Until then the page says the index is not there.

## Privacy

Private until the owner opens it. The server holds a tree readable, unlike the locked list in Your keeping, because
relatives must read and review it. In the public view a person who may be living is hidden, or a name at most; the proof
of any link that touches them is withheld, and their name is covered in quotations. Unknown counts as living unless the
years rule it out (110 years, reasoning through children). A quotation can name living people the tree does not know;
the page says so before a tree is opened. `data/families/` is never committed and never travels to another node.

## Why not on Gramps Web

The brief suggested building on it. It is good software, and a family can move there with the GEDCOM file. It was not used
as the base because the rule has to sit where a link is stored, which in Gramps is its core data model: that would be a
fork of a large separate application to keep up, beside a server that already has the keys, the signed writes and the
page. Revisit if families ask for charts, media or reports.

## Not in this version

DNA matching, record hints, paid sources, bulk import of public records, a directory of public trees, photographs.
