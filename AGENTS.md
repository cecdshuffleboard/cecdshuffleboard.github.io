# CECD Test website publishing

The saved CECD Record Keeper workbook is the sole authoritative source for
statistics. Follow the statistics publication rule in README.md. For any
tournament-placement or statistical change, generate and validate all
statistical datasets together using scripts/publish-statistics.py and the
current validated workbook. Run the `--check-published` check before committing.
Do not publish independent points corrections or upload the workbook itself.
If the workbook is unavailable or validation fails, inform the administrator
that the statistics are pending. Verify the live deployment after publication.
Do not modify the official CECD website or the WordPress preview unless
separately authorized.
