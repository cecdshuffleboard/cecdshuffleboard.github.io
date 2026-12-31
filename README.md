# CECD Website

## Statistics publication rule

The CECD Record Keeper Excel workbook is the single authoritative source of
District Masters, Hall of Fame, and Amateur Move-Up points. Never infer points
from a tournament report or update individual statistical tables independently.

For the GitHub **Test** website only, when publishing a tournament report that
changes placements, obtain the latest saved and validated Record Keeper
workbook and run the following as part of one publication. The complete
tournament report can include non-CECD finishers; the workbook supplies the
CECD points only. Photograph/caption-only changes do not require a new workbook.

```sh
python3 scripts/publish-statistics.py "/path/to/CECD workbook.xlsm" --as-of YYYY-MM-DD
python3 scripts/publish-statistics.py --check-published
```

The first command requires Python 3 and openpyxl. It checks saved workbook
entries against all four Masters divisions, each player's HOF season/lifetime
totals, and the three-year Move-Up totals. It checks that posted tournament
reports have corresponding workbook events and reconciles the latest report's
CECD placements in both directions. It updates the statistical datasets and a
publication receipt; the workbook is read only and never committed or uploaded.

Commit the resulting `index.html`, `masters-standings.json`, and
`statistics-publication.json` together with any tournament-results change, in
**one commit**. The second command requires only Python's standard library and
fails if published statistics or tournament placements differ from their
reconciled receipt. Run it again immediately before committing, then verify the
deployed site's totals. If a current workbook is missing or validation fails,
do not claim the statistics were updated; report the pending update to the
administrator. Do not change the official CECD website.

The WordPress preview is a separate test platform and is not modified by this
procedure.

GitHub's validation workflow also checks the receipt on relevant pushes and
pull requests. A failure flags a mismatched publication for correction.
The existing GitHub Pages automatic deployment remains unchanged; therefore
the pre-publication check must still pass before a commit is pushed.
