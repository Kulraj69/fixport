# fixport

An agent that ports legacy Python 2 code to Python 3 one unit at a time, built on Superlinked SIE for the Infer-a-thon (track: Agentic Engineering).

Superlinked has permission to republish this project as an example.

## What it does

fixport splits a module into units (class shells, methods, functions), then for each unit:

1. Retrieves context from already-ported units (SIE score/rerank).
2. Drafts a port with SIE generate.
3. Asks a second SIE generate call to act as a guard and return a JSON verdict.
4. Stages the unit into the module, compile-checks it, and runs the test suite.
5. Retries up to 3 times with the failure as feedback. Only work that does not make the suite worse is kept.

The test target is Beautiful Soup 3.2.2 (`legacy_src/BeautifulSoup.py`) against its own unit tests (`tests/test_bs3_ported.py`, 68 tests).

## Honest result

**37 of 68 tests pass** on `ported_bs.py` (`python -m pytest -q tests`). 31 fail. The pre-repair baseline was 0 of 68 (68 failed).

This is a partial port, not a finished one. Not all of that number comes from the model:

- The tool's output alone reached 9 of 68.
- **Hand patch 1:** I added `from html.entities import name2codepoint` to the module header. The Python 2 conditional import was lost when the header was ported, and 4 tests hit a NameError without it.
- **Hand patch 2:** I added `handle_starttag`, `handle_startendtag` and `handle_endtag` to `BeautifulStoneSoup`. They forward to the original `unknown_starttag` / `unknown_endtag`. Python 3's `HTMLParser` calls `handle_*`, while Beautiful Soup 3 relied on sgmllib's `unknown_*`. The model never found this, the tree was not being built, and this patch took the count from 9 to 37.
- A later repair pass over the main classes (job log in `demo/`) did not move the count.

Remaining failures are mostly Python 2 semantics (the `next()` method versus `__next__`, string/bytes handling in `UnicodeDammit`, SGML declaration and CDATA parsing that `HTMLParser` handles differently).

## Harness bugs found and fixed during the build

Early "passes" were not real. These were harness bugs, all fixed in `fixport/agent.py`:

- Staged code had wrong indentation.
- Module-level imports inside class bodies were not hoisted.
- Module functions were written after the classes that use them.
- Empty model output was accepted as a pass. The generator spent its token budget on reasoning, so `max_tokens` is now 14000 and empty code is rejected.
- A test collection error counted as a small failure number. It now counts as 9999.
- `StopParsing` was missing from the class list.
- Class shell prompts were truncated at 250 lines and cut off class attributes. The limit is now 600.

`demo/port_run_first_pass.log` is the log of an early repair run.

## Files

- `fixport/` the agent, extractor and SIE client
- `legacy_src/` Beautiful Soup 3.2.2 source
- `ported_bs.py` current port (tool output plus the two hand patches)
- `out/report.json` per-attempt record, with SIE credits used; `out/ported_bs.pre-repair.py` the baseline
- `demo/pytest_final.txt` final per-test result

## Run it

```
export SIE_KEY=...   # Superlinked SIE API key
python -m fixport.agent
python -m pytest -q tests
```

## License

fixport is Apache-2.0. The ported Beautiful Soup code keeps its original BSD-style license (see `NOTICE`).
