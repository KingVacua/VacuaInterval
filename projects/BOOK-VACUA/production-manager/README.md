# BOOK-VACUA production evidence validator

This portable standard-library validator originates in the Project Files
`BOOK-VACUA/production-v1` package. It checks structural records, prerequisite
gates, scoped files, hashes and recorded release evidence. It does not evaluate
likeness, story quality, user identity or canonical authority.

Run tests with:

```sh
python -m unittest discover -s projects/BOOK-VACUA/production-manager -p 'test_manager.py' -v
```

Run against a materialized production package with:

```sh
python projects/BOOK-VACUA/production-manager/manager.py --root /path/to/production-v1
```

The production plan, artwork and review receipts stay in Project Files. No
daemon, webhook, publication service or write-enabled BOOK-VACUA connector is
introduced by this module. PASS means recorded review evidence matches; it is
not a signed or independently authenticated approval.
