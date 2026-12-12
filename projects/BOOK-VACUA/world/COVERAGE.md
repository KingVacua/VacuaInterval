# Coverage of the world package

CI measures line coverage of `world` and holds a floor. `coverage-floor.json`
records the lowest allowed total. `coverage_gate.py` fails below that total.

The `coverage-ratchet` job in `.github/workflows/book-vacua-living-world-tests.yml`
runs the world tests under coverage, skips the test modules, and passes the
measured total to the gate. To check by hand, run the same two steps from
`projects/BOOK-VACUA`: coverage over the world package, then the gate with the
total that coverage prints.

The floor was 90 percent on 2026-12-12. The measured total then was 91 percent.
To lower the floor, change the file in a reviewed commit and say why.
