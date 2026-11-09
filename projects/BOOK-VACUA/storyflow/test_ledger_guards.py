"""Ledger-boundary containment; not authenticated approval provenance."""
import copy
import unittest
from test_resolver_safeguards import ResolverFixture, record

class TestLedgerGuards(ResolverFixture):
    def denied_unchanged(self, operation):
        before = copy.deepcopy(self.ledger.data)
        with self.assertRaises(ValueError):
            operation()
        self.assertEqual(self.ledger.data, before)

    def test_direct_fast_forward_always_denied(self):
        for approved in (False, True):
            with self.subTest(approved=approved):
                self.denied_unchanged(lambda: self.ledger.fast_forward(self.revision(user_approved=approved)))

    def test_revision_cannot_enter_through_append(self):
        self.denied_unchanged(lambda: self.ledger.append(self.revision(user_approved=True), "CANON"))

    def test_unapproved_canon_creation_denied(self):
        self.denied_unchanged(lambda: self.ledger.append(record("other"), "CANON"))

    def test_locked_target_cannot_fold_echo_or_dedupe(self):
        self.base["status"] = "LOCKED"
        for method in ("fold", "echo", "dedupe"):
            with self.subTest(method=method):
                sar = record("other", user_approved=True)
                if method == "dedupe":
                    operation = lambda: self.ledger.dedupe(sar)
                else:
                    operation = lambda: getattr(self.ledger, method)(sar, self.base)
                self.denied_unchanged(operation)

    def test_unapproved_canon_mutations_denied(self):
        for method in ("fold", "echo", "dedupe"):
            with self.subTest(method=method):
                sar = record("other")
                operation = (lambda: self.ledger.dedupe(sar)) if method == "dedupe" else (lambda: getattr(self.ledger, method)(sar, self.base, **({"status": "OPEN"} if method == "echo" else {})))
                self.denied_unchanged(operation)

    def test_detached_target_denied_and_identity_not_overwritten(self):
        self.denied_unchanged(lambda: self.ledger.fold(record("other", user_approved=True), copy.deepcopy(self.base)))
        self.denied_unchanged(lambda: self.ledger.append(record("base", user_approved=True), "CANON"))

    def test_open_addition_and_variant_remain_supported(self):
        added = self.ledger.append(record("other"), "OPEN")
        self.assertEqual(added["status"], "OPEN")
        before = copy.deepcopy(self.base)
        variant = self.ledger.add_variant(self.revision(), self.base, "review")
        self.assertEqual(self.base, before)
        self.assertEqual(variant["base"], self.entry_id)

if __name__ == "__main__":
    unittest.main(verbosity=2)
