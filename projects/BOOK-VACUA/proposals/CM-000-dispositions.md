# CM-000: Disposition ledger for CM-001 to CM-012

Record: BOOK-VACUA-CM-000-20261201
Status: Ledger of dispositions; not LOCKED canon; not part of BRAIN.md; not in WORKING-BIBLE.md
Approved by: Vacua (user), chat messages 2026-12-01 05:17 CST ("dispose as proposed"), 05:18 CST ("Choose option C for CM-008"), 05:20 CST ("Apply all proposed updates now"), 05:30 CST ("Fix ledger"), 05:35 CST ("Update ledger"), 05:40 CST ("Update the ledger"), 05:42 CST ("Accept CM-012"), 05:43 CST ("Show write 2 for approval", then approval of that write) and 05:45 CST ("Fix ledger")
Amended: 2026-12-01 05:23 CST. The two blocks are cleared after reading Sections 5, 16.3, 16.4, 16.6, 17.1 to 17.6 and 17.9, and CL-005. CM-001 and CM-008 are now ACCEPTED, and CM-006 decision A's supersession is final.
Amended: 2026-12-01 05:30 CST, user message "Fix ledger": the Verification state section is updated after the six status-line writes and a hash check. No disposition changed.
Amended: 2026-12-01 05:35 CST, user message "Update ledger": Sections 17.7 and 17.8 recorded as read (snapshot, 17.8 excerpt partial); the Limit line, the Verification state's last bullet and the Still open list are updated. No disposition changed.
Amended: 2026-12-01 05:40 CST, user message "Update the ledger": CM-012 (saved 05:40 CST, commit 101fd98) is added as OPEN with no disposition, and condition G is linked to it. CM-008's text is unchanged. No existing disposition changed.
Amended: 2026-12-01 05:43 CST, user message "Accept CM-012": CM-012 is ACCEPTED as a working proposal (its own Status line was written at 05:42 CST, commit c847b77). Condition G stays unconfirmed against the bible. CM-008's text is unchanged. No other disposition changed.
Amended: 2026-12-01 05:45 CST, user message "Fix ledger": the Verification state's stale receipts-only line is replaced and a rule is added so this section does not need rewriting after every ledger write. No disposition changed.
Base: main at 16c5947125045ab6bb54dd5a570f61d502227eb8. WORKING-BIBLE.md is unchanged by this file.
Dispositions: ACCEPTED, REJECTED, SUPERSEDED or BLOCKED. ACCEPTED means settled as a working proposal for the Chapter One draft. It does not mean canon. OPEN means saved but not yet dispositioned.
Limit: Sections 17.7 and 17.8 were read at 05:34 CST from the Project Files snapshot S01-WORKING-BIBLE.md, not the repo copy; the 17.8 excerpt was cut off partway through its YAML template. Neither section contains a Helena thought-box exception. The bible text otherwise came from the repo (through Section 16.3) and from the same snapshot (later sections), which matched the repo where they overlap.

## Dispositions

| Proposal | Disposition | Reason |
|---|---|---|
| CM-001 | ACCEPTED | Item 8's citation corrected: Section 5 governs thought boxes; Section 17.9 covers readiness and repair, and no Helena exception was found. Sections 17.7 and 17.8 also have none. Read back at 05:21 CST. |
| CM-002/003 | ACCEPTED | Read this session. Sign-off continuity fixed; fatigue values match CM-001. |
| CM-004 | ACCEPTED | User decision: Route A-prime, the note reads "Watch the road." |
| CM-005 | ACCEPTED | Working rubric, v0.1 weights unchanged (2026-12-01 05:15 CST). |
| CM-006 | ACCEPTED, decision A SUPERSEDED | The supersession by CM-008 is final now that CM-008 is accepted. Read back at 05:22 CST. |
| CM-007 | ACCEPTED | Notes cleaned and consistent with CM-010. |
| CM-008 | ACCEPTED with condition G | Forearm warmth is consistent with Section 1, Section 3 and CL-005. Condition G: page 7's night follows page 2's dusk, an assistant proposal because the bible does not fix that order (Section 16.4). CM-012 is the accepted working anchor chain for G; it does not confirm G against the bible. Read back at 05:20 CST and again at 05:39 CST. |
| CM-009 | ACCEPTED | Six panels, silent unnamed tiger cub, consistent with Section 15.2 and CM-003/CM-004. |
| CM-010 | ACCEPTED | Matches CM-004 Route A-prime; note-carry continuity fixed. |
| CM-011 | ACCEPTED as a proposal only | The CL-010 entry is not merged into Section 13; merging needs a separate decision. |
| CM-012 | ACCEPTED as a working proposal | Anchor chain VAC-P2-DUSK, VAC-P7-NIGHT, VAC-P4-EVE for condition G. R1 (page 2 before page 7) rests on CL-005, which is Proposed. R2 (page 7 is the night before page 4) rests on CM-008 A and CM-001. The gap between pages 2 and 7 stays open. Not merged into Section 10. |

## Verification state (Section 16.6 read-back)

- Status lines: every proposal file, CM-001 to CM-012, shows ACCEPTED in its own Status line.
- Read back as full text: CM-001, CM-006, CM-008 (also at 05:39 CST), and CM-000's 05:30 version.
- Hash and size checked against the write receipts: CM-002/003, CM-004, CM-005, CM-007, CM-009, CM-010, CM-011 (05:30 CST); CM-012's 05:42 version (c847b77, hash 9666a06) and CM-000's 05:43 version (fd71195, hash f9b9ac2) (05:44 CST). A matching hash shows the stored file equals what was written; it does not prove the content is right.
- Rule: this file does not record the check of its own latest version, because that check would itself need another write. The check of each new version of this file is reported in chat after the write and compared with the write receipt.

## Still open

- Page 10: no proposal yet (split close, watched treeline, Helena must not find the cub per Section 15.3). Section 17.7 limits Helena to observation, inquiry or confirmation and gates any rescue, which fits this.
- Section 17.8's excerpt was partial; no thought-box rule was seen in it.
- Condition G on CM-008 is unconfirmed against any bible timeline; the snapshot gives page 2 as dusk after rain and no order for page 7. CM-012 is the accepted working anchor but does not confirm it. Merging the anchors into Section 10 needs a separate decision.
- A saved proposal is not an occurrence and not canon (Section 16.6).
