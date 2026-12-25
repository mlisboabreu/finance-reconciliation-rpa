# How the project was run (agile notes)

One person, so this is a light Kanban with short iterations, not a full Scrum ceremony set.
Each item had a clear "done" check; the real order of work is below.

| Iteration | Stories (as a finance analyst I want...) | Done when |
|---|---|---|
| 1 | CSV files in a folder are validated and loaded into a database | valid rows loaded, bad rows listed with line and reason |
| 2 | invoices matched to payments with a clear status | status rule table in `docs/process.md` and tests for each status, including the due-date boundary |
| 3 | an Excel report with a summary | Summary sheet uses formulas over the detail sheet; test reads the workbook |
| 4 | the robot never loses or doubles data | same file twice, crash in the middle of a file, locked file, concurrent run: each has a test |
| 5 | someone can investigate a run | run id in every log line, `runs`/`processed_files`/`rejects` tables, `sql/audit_queries.sql` |

Practices actually used: small increments, tests written with each story, a mutation check (I broke the overdue boundary on
purpose to see whether a test failed, which led to one more test), a CI workflow for every push (not yet observed running), decisions written down in the docs.
Not done: sprint planning with a team, reviews by another person, estimation.
