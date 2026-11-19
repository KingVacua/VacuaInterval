import unittest
from world.namegen import propose, Registry, RESERVED
from world.ecosystem import Species, Habitat, run, pressure_events
from world.economy import Market, Ledger, buy, restock, pollution_from

def web():
    return {"grass": Species("grass", 0, 0.4, {}, 0.02),
            "vole": Species("vole", 1, 0.0, {"grass": 0.5}, 0.08),
            "owl": Species("owl", 2, 0.0, {"vole": 0.4}, 0.1)}

class NameTests(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(propose("s", "town", "civic", 3), propose("s", "town", "civic", 3))
    def test_registry_unique_open_and_not_reserved(self):
        r = Registry("seed"); names = [r.allocate(k, "civic")["name"] for k in ["town", "street", "building"] * 20]
        self.assertEqual(len(names), len(set(n.lower() for n in names)))
        for e in r.entries:
            self.assertEqual(e["status"], "OPEN")
            self.assertFalse(set(e["name"].lower().split()) & RESERVED)
    def test_bad_inputs(self):
        with self.assertRaises(ValueError): propose("s", "planet", "civic")
        with self.assertRaises(ValueError): propose("s", "town", "nope")
    def test_digest_stable(self):
        a, b = Registry("x"), Registry("x")
        for r in (a, b): r.allocate("person", "ity_ritual"); r.allocate("item", "gang")
        self.assertEqual(a.digest(), b.digest())

class EcoTests(unittest.TestCase):
    def test_nonnegative_and_deterministic(self):
        h1 = Habitat("h", 100, {"grass": 50, "vole": 10, "owl": 2}); h2 = Habitat("h", 100, {"grass": 50, "vole": 10, "owl": 2})
        a, b = run(h1, web(), 60), run(h2, web(), 60)
        self.assertEqual(a, b)
        for row in a:
            for k, v in row.items():
                if k != "t": self.assertGreaterEqual(v, 0.0)
    def test_pollution_hurts(self):
        clean = Habitat("c", 100, {"grass": 50, "vole": 10, "owl": 2})
        dirty = Habitat("d", 100, {"grass": 50, "vole": 10, "owl": 2}, pollution=0.9)
        run(clean, web(), 40); run(dirty, web(), 40)
        self.assertLess(sum(dirty.pop.values()), sum(clean.pop.values()))
    def test_events_are_open(self):
        h = Habitat("h", 100, {"grass": 50, "vole": 10, "owl": 2}, pollution=1.0)
        for e in pressure_events(run(h, web(), 80), floor=1.0): self.assertEqual(e["status"], "OPEN")

class EconTests(unittest.TestCase):
    def mk(self):
        m = Market("yard", {"rebar5": 10.0}, {"rebar5": 40.0}, {"rebar5": 40.0})
        l = Ledger(); l.mint("site", 1000, "seed"); l.mint("supplier", 100, "seed"); l.mint("yardshop", 100, "seed")
        return m, l
    def test_conservation(self):
        m, l = self.mk(); t0 = l.total()
        buy(m, l, "site", "yardshop", "rebar5", 10); restock(m, l, "yardshop", "supplier", "rebar5", 10)
        self.assertEqual(l.total(), t0); self.assertEqual(l.minted, t0)
    def test_scarcity_raises_price(self):
        m, l = self.mk(); p0 = m.price("rebar5"); buy(m, l, "site", "yardshop", "rebar5", 30)
        self.assertGreater(m.price("rebar5"), p0)
    def test_no_overdraft_or_oversell(self):
        m, l = self.mk()
        with self.assertRaises(ValueError): buy(m, l, "supplier", "yardshop", "rebar5", 40)
        with self.assertRaises(ValueError): buy(m, l, "site", "yardshop", "rebar5", 999)
    def test_coupling_capped(self):
        self.assertEqual(pollution_from(1e9), 1.0); self.assertEqual(pollution_from(-5), 0.0)

if __name__ == "__main__": unittest.main()
