# BRAIN

version: 1
status: ACTIVE
owner: Vacua
operator: Apollyon
file: canon/BRAIN.md
repo: KingVacua/VacuaInterval
updated: 2026-10-25

This is the one file. Every project uses it. Projects do not read each other.

## Law

1. A session is a limb. This file is the brain.
2. A session reads the Law, the Index, and its own project section. Nothing else.
3. Another section opens only when Vacua names that project in the same message. A vague echo is not a reference. The name must be explicit.
4. A named cross-read lasts for that patch only. It does not stay open.
5. New information deepens. It does not silently replace.
6. An overlap inside the same section becomes a hybrid: the shared core, plus one element neither line had alone. Keep the parent lines.
7. An overlap across sections is refused unless Vacua named the other section. Refused lines are not stored.
8. Only Vacua sets LOCKED or RETIRED. Apollyon may propose. Proposals stay OPEN or HYBRID.
9. If a fact is not in this file, it was not injected. No session is watching other chats in the background.
10. Do not invent canon to fill a gap.

## Patch

```
INJECT
project:
role:
what:
where:
how: ADD | DEEPEN | HYBRID | RETIRE-PROPOSAL
overlap-with:
hybrid-element:
source-project: THIS | named by Vacua
vacua-ref:
status: OPEN
```

If source-project is not THIS and vacua-ref is empty, deny the patch.

## How

- ADD: nothing like this is in the section
- DEEPEN: same fact, more depth, old line stays
- HYBRID: two lines in the same section clash or repeat; write a third line and keep the parents
- RETIRE-PROPOSAL: suggest an old line stop being used; Vacua must accept it

## Session start

Read this file. Load Law + Index + the named project section. If the project has no section, add an empty section header and stop. Do not copy facts in from memory or from another section.

## After a durable change

Emit one patch per new fact into that project's section. Do not paste the chat. Do not treat a summary as canon.

## Index

- BOOK-VACUA: The Book of Vacua / I Am the King
- BOOK-GRAPHIC: graphic novel / WannaApocalypse production
- BOOK-OCCULT: separate occult book
- ENGINE: Ap-Con, Orca, Apollyon, thread injection

## BOOK-VACUA

status: SEALED
facts: none
patches: BOOK-VACUA-0001 (OPEN)
conflicts: none
retired: none

### BOOK-VACUA-0001

project: BOOK-VACUA
role: Brain
what: The approved recurring visual direction for The Book of Vacua is cinematic painterly realism: naturalistic anatomy, weathered tactile surfaces, atmospheric depth, and soft directional light against deep shadows. Use charcoal, storm-gray, earthy brown, aged gold, and restrained ivory, with selective warmth, luminous highlights, and purposeful ruby-red accents. Preserve approved character likeness and design continuity; adapt lighting, palette, and composition to each scene rather than making every image identical.
where: Book_of_Vacua_Visual_Direction_v1.0.md, Approved recurring art direction
how: ADD
overlap-with: none
hybrid-element: none
source-project: THIS
vacua-ref: BOV-VIS-001; Vacua requested routing this proposal to GitHub and confirmed the three-item scope on 2026-10-25
status: OPEN

## BOOK-GRAPHIC

status: SEALED
facts: none
patches: none
conflicts: none
retired: none

## BOOK-OCCULT

status: SEALED
facts: none
patches: none
conflicts: none
retired: none

## ENGINE

status: SEALED
facts: none

### PATCH-0001

project: ENGINE
role: thread-injection
what: BRAIN.md is the shared instrument. Each project is a sealed section. Cross-project facts move only when Vacua names the other section.
where: this file
how: ADD
overlap-with: none
hybrid-element: the explicit name is the only gate
source-project: THIS
vacua-ref:
status: OPEN

conflicts: none
retired: none
