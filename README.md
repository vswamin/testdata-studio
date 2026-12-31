# Test Data Studio

Creates test data from source-to-target mappings (STTM) and checks, by running the joins,
that each row is kept or rejected where expected.

![Test Data Studio](docs/screenshot.png)

## What it does
- Starts from one record that passes every join and filter, then changes one thing per scenario
- Reports the step at which a rejected row drops out
- Lists unclear points in the mapping and the assumption made for each
- Exports Excel and SQL insert scripts

## Current limits (early prototype)
- Works only for the two sample mappings (finance revenue, mobile weekly plan). Their rules and SQL are hand-written.
- No AI step yet: a new STTM can be viewed but not processed.
- Verified on DuckDB only.

## Run
    pip install -r requirements.txt
    streamlit run app.py                  # web page
    mkdir -p output && python run.py      # command line

The web page needs the matching sample STTM workbook as the upload.

## Roadmap
1. AI reads a new STTM into structured rules for review
2. Self-repair loop for rows filtered out unexpectedly
3. Mutation testing of the SQL

## Licence
Apache 2.0. See `LICENSE` and `NOTICE`.
