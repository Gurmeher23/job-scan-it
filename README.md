# job-scan-it

A small daily scan of senior legal, compliance, QHSE and sustainability postings in Northern Italy.
It runs on GitHub Actions every evening, reads Indeed Italia and LinkedIn through
[python-jobspy](https://github.com/speedyapply/JobSpy), filters by title and freshness, and writes:

- `latest.md`: the current list, newest and most senior first, with a short snippet per posting
- `latest.csv`: the same rows as a table
- `seen.csv`: every posting already reported, so new ones are marked NEW

Everything that drives the scan is in `config.json` (search terms, two anchor cities, title include and
exclude words, sector warning words). No personal data is stored here.

Run it by hand: `pip install -r requirements.txt && python scan.py`.
Trigger it on GitHub: Actions tab, "daily-scan", "Run workflow".

The list is meant to be read by a person or pasted into an assistant that does the verdicts and the
application packages. Always open a posting before applying; listings close within days.
