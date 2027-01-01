# Test Data Studio

Creates test data from source-to-target mappings (STTM) and checks, by running the joins,
that each row is kept or rejected where expected.

![Test Data Studio](docs/screenshot.png)

## What it does
- Starts from one record that passes every join and filter, then changes one thing per scenario
- Reports the step at which a rejected row drops out
- Lists unclear points in the mapping and the assumption made for each
- Exports Excel and SQL insert scripts

## Two modes
- **Built-in samples:** finance revenue and mobile weekly plan, with hand-written rules and SQL.
- **AI (any STTM):** Claude reads the file, you review the rules, then it generates scenarios and SQL, runs them and repairs failures.

## Current limits (early prototype)
- The AI mode has been tested only with a scripted stand-in, not yet with the live API.
- Verified on DuckDB only.
- STTM contents are sent to the Anthropic API in AI mode. Use dummy or approved documents.

## Run
    pip install -r requirements.txt
    streamlit run app.py                  # web page
    mkdir -p output && python run.py      # command line

For AI mode, set your key first (never commit it):

    export ANTHROPIC_API_KEY="your-key"        # Mac / Linux
    $env:ANTHROPIC_API_KEY="your-key"          # Windows PowerShell

A made-up insurance STTM is in `samples/`.

## Roadmap
1. Prove the AI mode on more mappings
2. Mutation testing of the SQL
3. Other database dialects

## Licence
Apache 2.0. See `LICENSE` and `NOTICE`.
