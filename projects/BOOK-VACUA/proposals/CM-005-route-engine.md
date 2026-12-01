# CM-005: Route Engine v0.1

Record: BOOK-VACUA-CM-005-20261201
Status: ACCEPTED as a working rubric (v0.1 weights unchanged); not LOCKED canon; not part of BRAIN.md; not in WORKING-BIBLE.md
Occurrence: proposed (not a scene occurrence)
Requested by: Vacua (user), chat messages 2026-12-01 02:41 CST ("draft the Route Engine" and "save CM-005")
Disposition: ACCEPTED by Vacua (user), chat message 2026-12-01 05:15 CST ("accept 1"), after the options were laid out at 05:14 CST. The lenses, weights and score scale are kept as written. Revisit the weights after about three more real decisions.
Related: CM-004 (first worked example)
Base: main at 16c5947125045ab6bb54dd5a570f61d502227eb8. WORKING-BIBLE.md is unchanged by this file.
The lenses, weights and score scale are assistant proposals, not bible terms. Accepting them as a working rubric does not make them canon.

## Purpose and authority

The engine checks each story decision against canon first, scores the surviving routes, and recommends one. It never locks a decision. Only the user locks, and canon promotion follows the repo workflow.

## Pipeline

| Step | Action | Output |
|---|---|---|
| 1. Frame | State the decision, trigger and affected pages. | Decision line |
| 2. Generate | Write 2-4 candidate routes, including a "cut it" option. | Route list |
| 3. Gate | Check each route against locked canon and recorded CM decisions. | Pass, Conditional or Veto |
| 4. Score | Rate surviving routes 0-10 on seven lenses. | Score table |
| 5. Test | Check the margin and the weight sensitivity. | Tie or clear winner |
| 6. Recommend | Name the top route and its trade-off. | Recommendation |
| 7. Decide | The user confirms, changes or rejects. | OPEN CM record |

## Gate rules

- Veto: a route that breaks a locked rule is dropped before scoring (for example, threads meeting, or a cub that speaks or uses telepathy).
- Conditional: if a check needs a bible passage not read this turn, the route passes only conditionally and the record says so.
- Scope: the gate checks only the bible and saved CM files. Anything else is flagged as unchecked.

## Scoring lenses

| Lens | Weight | Theory source | Question |
|---|---|---|---|
| Promise and payoff | 20 | Sanderson | Does it honor what earlier pages promised? |
| Causality | 20 | Swain; Parker and Stone | Does it follow from the last beat? |
| Want vs. need | 15 | Truby; Weiland | Does it pressure the character's flaw? |
| Structure position | 15 | Save the Cat; Freytag | Is it in the right place in the arc? |
| Thread parallel | 15 | Kishotenketsu | Do the two threads echo without meeting? |
| Thread logic | 10 | Card's MICE quotient | Does it open or close the right thread? |
| Reversibility | 5 | OPEN/LOCKED rule | How cheap is it to undo? |

Weighted total = sum(weight x score) / 10. Maximum 100.

## Decision rules

| Condition | Result |
|---|---|
| Lead of 5 points or more | Recommend the leader. |
| Lead under 5 points | No recommendation; ask the user. |
| Leader flips after moving 15 weight points | Flag the result as fragile. |
| Top route is only Conditional | Require the missing bible check before locking. |

## Ledger block (added to each CM file)

```
Decision: <one line>
Routes: A <..>; B <..>; C <..>; D <cut>
Gate: A Pass | B Pass | C Conditional (<reason>) ...
Scores: lens x route table, weighted totals
Margin: <points>; sensitivity: <result>
Recommendation: <route> because <trade-off>
Chosen by: <user>, <date/time>
```

## Limits

- Scores are the assistant's judgment; they inform the user's decision and do not replace it.
- This is a plain weighted rubric, not machine learning, quantum or learned scoring. Nothing is trained.
- Weights are untested. The only worked example is CM-004, where the user chose a route (option 2, Route A-prime) other than the one the original scoring favored. That is allowed: the engine recommends and the user decides.

## Resolved and open choices

- Resolved (2026-12-01 05:15 CST): keep the starting weights as v0.1; keep this as a proposal file outside the bible for now.
- Open: revisit the weights after about three more real decisions; whether to fold the engine into the bible after review.
