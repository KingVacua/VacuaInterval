# Opinion contradiction rule

Document class: OPERATIONAL_RULE. Status: `PROPOSED`, not canon.
Scope: `BOOK-VACUA` only. This file does not change `canon/BRAIN.md` or the Working Bible.
Source: the build session "Build all of these missing items" (https://www.perplexity.ai/search/5376997f-94f8-45b8-a71e-c4b834154e13), turn 16, preserved as drafted.

A contradiction is kept. It is not erased or averaged, and it is not treated as the truth of the book.

## Two different clashes

A disagreement between characters is not a contradiction. Each character keeps their own opinion. The link between them is a tension, and neither record is retired because the other exists.

A contradiction is one character holding two claims on one subject that cannot both be that character's position. Both parent opinions stay. The newer one does not become the sole position just because it is newer.

## Record

```yaml
contradiction_id: BV-CON-NNN
character_id: ""
subject: ""
parent_ids: []            # at least two opinion ids
relation: incompatible
handling: HOLD
hybrid_id: ""             # empty unless Vacua asks for a hybrid
status: OPEN
```

`HOLD` means both parents remain active. Neither can be `LOCKED` as the only opinion on that subject. A later opinion does not retire an earlier one. Only Vacua can set `RETIRED`.

## Limits

- An opinion does not correct a canon fact. If a claim disputes a locked fact, the fact stays and the opinion is marked `disputes`. The opinion can be wrong in the story without being deleted.
- A hybrid is allowed only when Vacua asks for one, and only when the third claim has an element neither parent had alone. If that element is not there, no hybrid is written, and the parents remain in `HOLD`.

Basis for opinion records: [characters/OPINION-BASIS.md](../characters/OPINION-BASIS.md).
