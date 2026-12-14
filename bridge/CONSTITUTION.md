# The Canon Bridge Constitution

Version 1.0. Project: BOOK-VACUA. Status: OPEN specification, not canon.

## 0. Higher law

`canon/BRAIN.md` is the higher law. This document cannot override it. If a rule here conflicts
with the Law, the Law wins and the bridge stops. This document does not set LOCKED or RETIRED.
Only Vacua does that.

## 1. Purpose

The bridge carries sealed text and returned proposals between two places:

- GitHub holds the text and its history.
- A Perplexity session reads one project and returns proposals.

The bridge keeps the same safety logic as the token bridge: custody, attested delivery, replay
guards, a rate limit, a circuit breaker and a clean exit. The asset is a canon edition, not a
token.

## 2. One project

One deployment serves one project. This deployment serves BOOK-VACUA. Cross-project reads
cannot be expressed: a session is bound to one project ID, and every grant carries that ID.

## 3. Text stays off chain

The chain holds content hashes, labels, repository paths and times. It never holds scene text,
notes, names of real people, credentials or private keys. A hash proves integrity, not truth.

## 4. Offices and powers

| Office | Holds | Can do | Cannot do |
|---|---|---|---|
| Sovereign | Vacua's key or multisig | Promote, retire, unlock, revoke a grant | Nothing else |
| Curator | Operator key | Record an edition, bind a session to the project | Promote, unlock, retire, mint |
| Guardian | Monitor key | Pause new grants | Unpause, promote, move text |
| Validators | M-of-N keys | Attest one grant digest | Change status, promote, move text |
| Ops admin | Multisig | Set the grant budget, manage roles, unpause | Touch canon status or custody |
| Session | One Perplexity thread key | Read its project and return proposals | Read another project, promote |

The sovereign address is immutable. No role admin can replace it.

## 5. Status

- OPEN: working text. It may be read, and it is not canon.
- LOCKED: canon. Only the sovereign sets it.
- RETIRED: closed. It can never be read or locked again.

A curator can only record OPEN editions. The bridge never invents canon.

## 6. No silent replacement

Revision N+1 must name the content hash of revision N. A different parent is refused. The
history of hashes stays visible, so a quiet rewrite is detectable.

## 7. Bounded access

- A grant expires. The maximum life is 30 days.
- A grant budget limits new grants per window. The hard ceiling is 256 per window.
- One session can hold one open grant per artifact.
- A grant records the status label that the validators signed.

## 8. Exit

The session can always burn its grant, even while the bridge is paused. Unlock and retire
require zero open grants. Text does not leave a reader's hands without that reader's exit or
the sovereign's revocation.

## 9. Proposals

A burn may return a hash of a proposal. That proposal stays OPEN. It is not canon. Only the
sovereign can promote an edition, and promotion is a separate act on chain.

## 10. Failure and change

- A fault pauses new grants. Burns stay open.
- A leaked session key is revoked by the sovereign.
- The contract is not upgradeable. A change means a new deployment and a new version of this
  constitution. No admin key can edit these articles.

## 11. Evidence

Every lock, promote, retire, unlock, grant, burn and revoke emits an event. The off-chain tool
re-hashes each file and reports drift. Do not claim a save, a delivery or a canon state without
that evidence.

## Amendment

This constitution changes only by deploying a new bridge and publishing a new version. The old
deployment keeps its record. A change of text in this file without a new deployment is not a
change of the bridge.
