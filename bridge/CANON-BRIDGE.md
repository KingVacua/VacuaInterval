# Canon Bridge: design note

How the token bridge's safety logic serves the living Bible and the story, with GitHub as the
archive and Perplexity as the reader. The governing rules are in [CONSTITUTION.md](CONSTITUTION.md).
The higher law is `canon/BRAIN.md`.

## 1. What moves

| Token bridge | Canon bridge |
|---|---|
| ERC-20 amount | One artifact edition (a scene, draft, note or record) |
| `lock` escrows tokens | `lock` records a content hash already saved in GitHub |
| Wrapped `mint` creates supply | `mintGrant` creates a time-bounded read grant for one session |
| `burn` destroys supply | `burnGrant` closes the grant and may return a proposal hash |
| `unlock` releases escrow | `unlock` returns custody to GitHub when no reader holds it |
| `totalLocked >= supply` | every open grant has a locked edition |
| Nonce | Grant ID |
| Route binding | One project ID plus a session binding |
| M-of-N validator attestation | Same `ValidatorSet`, same threshold rule |
| Outflow rate limit | Grant budget per window |
| Pause | Stops new grants; burns still work |
| Two-step admin with delay | Same `AccessControlDefaultAdminRules` |

The supply invariant becomes: **no grant exists without a locked edition**. The campaign checks
this after random lock, promote, mint, burn, unlock and retire calls.

## 2. Roles in the text workflow

- **Vacua (sovereign)** reads a chapter, decides it is canon, and calls `promote`. Vacua's key is
  immutable in the contract.
- **Apollyon / curator** saves the file to GitHub, computes its hash, calls `lock`, and binds a
  Perplexity session key. The curator cannot promote.
- **Validators** (for example, two review keys) check that the grant names the right artifact,
  hash, project, session and status. They sign the EIP-712 digest. They cannot change canon.
- **The session** reads the text in Perplexity, writes a proposal, and calls `burnGrant` with the
  proposal hash. The proposal stays OPEN.
- **The guardian** pauses new grants during an incident. Readers can still exit.

## 3. Flows

### Save and seal a scene

1. Write the scene to the repository: `canon/` or `projects/BOOK-VACUA/`.
2. Run `canon_bridge.py lock --artifact scene-01 --file ... --repo-path ...`. The tool checks the
   repository path, the revision and the parent hash, then records the SHA-256 digest.
3. The curator calls `lock(artifactId, contentHash, parentHash, revision, uri)` on chain.
4. Vacua calls `promote(artifactId)` when the scene becomes canon. This is a separate decision.

### Let a session read it

1. The curator calls `bindSession(session, BOOK_VACUA)` once.
2. Two validators sign `grantDigest(grantId, artifactId, session, expiry)`.
3. Anyone relays `mintGrant(...)`. The grant stores the content hash and the status label.
4. The session reads the file from GitHub and checks its hash against the grant.

### Return a proposal

1. The session calls `burnGrant(grantId, proposalHash)`.
2. The proposal is saved as OPEN working material. It is not canon.
3. The sovereign decides whether a later edition is promoted.

## 4. Why this is constitutional

- Canon status cannot be bought, minted or delegated. Only the immutable sovereign address sets
  LOCKED.
- A curator can record a fake hash, but cannot make it canon. A validators' quorum can grant a
  read, but cannot change the label or promote.
- The hash chain makes silent replacement visible.
- Access is time-bounded and rate-limited.
- No reader holds the text when custody returns to GitHub.
- The code is not upgradeable. A change needs a new deployment and a public amendment.

## 5. Threats and answers

| Threat | Answer |
|---|---|
| Curator locks a file that is not in GitHub | `verify` re-hashes the file; the sovereign checks before `promote` |
| Stolen session key | Grants expire; the sovereign calls `revokeGrant` |
| Validator collusion | Threshold majority; validators still cannot promote |
| Replay of a grant | Unique grant ID; one open grant per session per artifact |
| Cross-project leak | One project per deployment; session binding; project ID in the digest |
| Quiet rewrite of canon | Revision N+1 must name hash N |
| Public chain leaks private text | Only hashes, paths and labels go on chain |
| Chain reorg | Wait for finality before treating a grant as delivered |
| Admin key abuse | Admin cannot promote, unlock, retire or replace the sovereign |

## 6. Limits

- The bridge does not write to GitHub and does not call Perplexity. The tool prepares records;
  people and existing integrations do the rest.
- It does not store text, images or audio.
- It does not decide canon. It records the decision that Vacua makes.
- It does not manage keys.
- A grant proves that validators attested a hash and a label. It does not prove that a session
  read the text or understood it.
- Hashes prove integrity, not truth or approval.

## 7. Deployment

Constructor:

```
CanonBridge(
  admin,                 // ops multisig
  adminTransferDelay,    // e.g. 2 days
  sovereign,             // Vacua's key or multisig, immutable
  curator,               // operator key
  guardian,              // pause-only key
  validatorSet,          // existing ValidatorSet, M-of-N
  projectId,             // cast keccak "BOOK-VACUA"
  grantCapacity,         // <= 256
  grantWindow            // seconds
)
```

`projectId` is `keccak256("BOOK-VACUA")`. Deploy one instance per project. Do not reuse an
instance across projects.

## 8. Off-chain tool

`tools/canon_bridge.py` is a standard-library Python tool. It keeps a local ledger of hashes,
editions and grants. It refuses to promote.

```
python3 tools/canon_bridge.py hash canon/scene-01.md
python3 tools/canon_bridge.py lock --artifact scene-01 --file canon/scene-01.md \
    --repo-path canon/scene-01.md
python3 tools/canon_bridge.py grant --artifact scene-01 --session 0x... --ttl-hours 24
python3 tools/canon_bridge.py burn --grant 0x... --proposal-hash 0x...
python3 tools/canon_bridge.py verify
python3 tools/canon_bridge.py status
```

The ledger is JSON and stays in the repository or in a private operations store. It is not canon.

## 9. Verification

- `forge test --match-contract Canon` runs 27 unit tests and the invariant campaign.
- `python3 -m unittest discover -s tools -p "test_*.py"` runs the tool tests.
- The campaign runs 512 sequences of 50 calls. It checks three properties: every open grant has
  a locked edition, the per-artifact counter matches, and a retired edition is released.
