# Character opinion basis

Document class: OPERATIONAL_RULE. Status: `PROPOSED`, not canon.
Scope: `BOOK-VACUA` only. This file does not change `canon/BRAIN.md` or the Working Bible.
Source: the build session "Build all of these missing items" (https://www.perplexity.ai/search/5376997f-94f8-45b8-a71e-c4b834154e13), turn 15, preserved as drafted.

An opinion is what a character holds. It is not a fact about the world, and it does not become lore because it is repeated.

## Record

A record needs all of these fields. If one is missing, the record stays `OPEN` and is not promoted.

```yaml
opinion_id: BV-OP-NNN
character_id: ""          # must already exist in this context
subject: ""               # what the opinion is about
claim: ""                 # the opinion, in that character's terms
basis: witnessed | told | inferred | unknown
source_ref: ""            # scene, line, or Vacua instruction
contradicts: []           # other opinion ids in this book
status: OPEN
```

## Rules

- Writing an opinion does not create a character. The character record must exist first. As of 2026-11-18, the only character record is [Vacua](VACUA.md).
- `unknown` is a valid basis. A missing reason is not filled in.
- Two opinions may clash. The clash is kept, and it is not merged into one hybrid unless Vacua asks for that patch. See [the contradiction rule](../conflicts/OPINION-CONTRADICTION-RULE.md).
- `BOOK-VACUA-0001` stays a visual-direction patch. It does not supply a voice, a judgment, or a belief.

No opinion records exist yet.
