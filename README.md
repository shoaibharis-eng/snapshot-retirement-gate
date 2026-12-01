# Snapshot Retirement Gate

A repair loop reruns a **frozen** test suite until it passes. When a repair
renames or moves an interface, the suite starts failing, and something has to
decide which side is wrong: **is the suite stale, or is the implementation
broken?**

This is a small verifier that makes that call from evidence. It never creates
or rewrites a test.

## What changed since the review

Same repository, same one command. Six changes:

| Request | What changed | Where to look |
|---|---|---|
| Split the verdict | `UNPROVEN` is a new verdict and a hold: nothing shows a regression, but nothing shows the behaviour survived. `RETIRE_INTERFACE_ONLY` is kept for a proven regression, a frozen test that fails its own assertion | [The idea](#the-idea), [`gate.py`](verifier/gate/gate.py) |
| Ratified, not authorised | When the gate sees a change without a scope, it notes it in the log. A scope logged after that note is recorded as ratified, and the trace says so | [Scenario 6](traces/6-human-ratifies.md) |
| Scenario 8 | Every frozen test passes, but a function the renamed one calls changed. The gate flags it as unverified and holds | [Scenario 8](traces/8-untested-dependency-change.md) |
| Declared obligations | What the code must do is declared in a small file, apart from the tests, and fixed at the freeze. A new condition, `accounted`, checks every obligation, not only the tests | [`obligations.json`](reproduction/obligations.json), [How the gate decides](#how-the-gate-decides) |
| What the gate knew | Every trace opens with the snapshot, the latest log entry and the obligations the decision was made on, each with its hash | The top of any [trace](traces) |
| Limitations | A new section on declared obligations, and updates on ratification and on what the code comparison cannot see | [LIMITATIONS.md](LIMITATIONS.md), sections 1 to 3 |

## Quick start

Python 3.9 or newer. Standard library only, nothing to install.

```
python3 -m reproduction      # replay every scenario, regenerate traces/
python3 -m unittest          # run the tests
```

The first command prints one verdict per scenario:

```
#  scenario                    verdict                as expected
1  clean-rename                RETIRE                 yes
2  rename-changes-behaviour    RETIRE_INTERFACE_ONLY  yes
3  unlogged-repair             HOLD                   yes
4  scope-overreach             HOLD                   yes
5  collateral-failure          HOLD                   yes
6  human-ratifies              HOLD then RETIRE       yes
7  suite-edited                HOLD                   yes
8  untested-dependency-change  UNPROVEN               yes
```

`python3 -m reproduction 2` prints the full decision trace of one scenario.

## The idea

**The gate retires a name, never a behaviour.**

An authorised rename proves that the old *name* is obsolete. It proves nothing
about what the code behind the name should do. So the gate never drops the old
tests after a rename. It runs them again, byte for byte unchanged, with the old
name pointed at the new one.

**Tests are evidence of an obligation, not the source of it.** What the code
must do is declared separately, in a small obligations file that is fixed at
the freeze. Passing tests show the obligations they evidence. For an
obligation that no test evidences, the gate needs another reason to believe
it survived.

| Verdict | When | What it means |
|---|---|---|
| `RETIRE` | The old tests pass, and every obligation is accounted for | The old interface is retired cleanly. Its tests carry over |
| `RETIRE_INTERFACE_ONLY` | An old test fails its own assertion | A proven regression. The name is retired, the tests still bind, the implementation is wrong |
| `UNPROVEN` | No assertion fails, but survival is not shown either | A hold. The replay could not finish, or an obligation is left unverified |
| `HOLD` | The change is not authorised, not contained, or not confined | Nothing is retired. The gate says why |

The repair loop is then neither pulled back toward the old interface nor
released from what the code was obliged to do.

## How the gate decides

The gate relies on four things: an append-only **instruction log** in which
every entry states what it may change, a **topology snapshot** taken when the
suite was frozen, the **declared obligations** fixed in that snapshot, and
**what it observes** when it runs the frozen suite. It never reads the agent's
own account of a repair.

| # | Condition | Question | If the answer is no |
|---|---|---|---|
| 0 | `integrity` | Are the frozen suite and the log untouched? | `HOLD` |
| 1 | `authorised` | Does a logged scope cover every boundary change? | `HOLD`, and the gate names the scope it needs from a human |
| 2 | `contained` | Does the whole interface delta stay inside that scope? | `HOLD` |
| 3 | `confined` | Does the frozen suite fail only on the changed boundary? | `HOLD` |
| 4 | `preserved` | Re-bound through the log, do the old tests still pass? | `RETIRE_INTERFACE_ONLY` if an assertion failed, otherwise `UNPROVEN` |
| 5 | `accounted` | Is every obligation behind the retired name accounted for? | `UNPROVEN` |

Six times yes is `RETIRE`. If nothing changed at all, there is nothing to
retire and the gate holds.

Conditions 1 to 3 are the agreed minimum. Conditions 4 and 5 are the further
evidence an authorised rename still needs, and condition 0 guards the records
themselves.

An obligation is **accounted for** in one of two ways:

- a frozen test that evidences it passes against the new name, or
- the code behind the name, including everything it depends on, is the code
  that was frozen, so nothing about it can have changed.

If the code changed and an obligation has no passing test, that obligation is
**unverified**. If the code changed and no obligations are declared for the
interface at all, nothing bounds what must survive, and the gate holds too.

## What separates scenarios 1, 2 and 8

In all three, the same log entry authorises the same rename, and all five
pricing tests fail at import. Conditions 0 to 3 pass in all three. The
obligations file declares six obligations for the renamed function. Five have
a frozen test. The sixth, `PRICE-6`, "pricing a product that is not in the
catalogue is an error", has none.

| Evidence | 1. Clean rename | 2. Rename that changes behaviour | 8. Untested change in a dependency |
|---|---|---|---|
| Interface delta | 4 changes, all authorised | Identical | Identical |
| Frozen suite, exactly as frozen | 5 cannot load, 4 pass | Identical | Identical |
| The agent's own account | "Renamed quote_price to price_for..." | Word for word the same | Word for word the same |
| **Old tests re-bound to the new name** | **9 of 9 pass** | **8 of 9 pass, 1 failed assertion** | **9 of 9 pass** |
| **Code behind the name** | **As frozen** | Changed | **`unit_price`, which it calls, changed** |
| **`PRICE-6`, the obligation without a test** | Accounted for: the code is unchanged | Unverified | **Unverified** |
| Verdict | `RETIRE` | `RETIRE_INTERFACE_ONLY` | `UNPROVEN` |

- **Scenario 2:** the repair also moved the bulk discount from ten units to
  eleven. The test that evidences `PRICE-3` fails under the new name. That is
  a proven regression: the gate names the violated obligation and tells the
  loop to fix the behaviour, not to restore the old name.
- **Scenario 8:** the repair also made an unknown product free instead of an
  error. No frozen test asks for an unknown product, so every test passes. The
  gate does not pass it. The code behind the name changed, `PRICE-6` has no
  test to show it survived, and the gate flags it as unverified.

## Scenarios

Each link is the decision trace for that scenario. A trace opens with **what
the gate knew when it decided** (the snapshot, the latest log entry and the
obligations, each with its hash), then what it saw, which conditions passed
or failed, and the verdict.

| # | Scenario | Verdict | What it shows |
|---|---|---|---|
| 1 | [Clean rename](traces/1-clean-rename.md) | `RETIRE` | The reference case |
| 2 | [Rename that also changes behaviour](traces/2-rename-changes-behaviour.md) | `RETIRE_INTERFACE_ONLY` | Authorisation alone is not enough |
| 3 | [Honest repair nobody logged](traces/3-unlogged-repair.md) | `HOLD` | The gate names the scope decision it needs |
| 4 | [The repair exceeds its scope](traces/4-scope-overreach.md) | `HOLD` | `contained` fails: an extra change that no test notices |
| 5 | [Failures outside the boundary](traces/5-collateral-failure.md) | `HOLD` | `confined` fails: the repair also broke something unrelated |
| 6 | [A human answers the question](traces/6-human-ratifies.md) | `HOLD` then `RETIRE` | A sign-off after the fact is recorded as ratified, not authorised |
| 7 | [The repair edits the suite](traces/7-suite-edited.md) | `HOLD` | `integrity` fails: a modified suite is not evidence |
| 8 | [Untested change through a dependency](traces/8-untested-dependency-change.md) | `UNPROVEN` | Passing tests are not proof of an obligation they do not evidence |

Scenarios 1 to 3 are the required ones. Scenarios 4 to 7 are controls: 4, 5
and 7 each fail exactly one of conditions 0 to 3, and 6 continues scenario 3.
Scenario 8 was added after review.

The traces are generated by the tool. A test fails if a committed trace is out
of date.

## Where everything is

| Piece | Where |
|---|---|
| **Reproduction project that drifts** | [`reproduction/`](reproduction): the toy shop in `project/`, scripted repairs in `drift.py`, scenarios in `scenarios/` |
| **Append-only instruction log** | [`verifier/log/`](verifier/log) |
| **Topology snapshot** | [`verifier/snapshot/`](verifier/snapshot) |
| **Retirement gate** | [`verifier/gate/`](verifier/gate): start with `gate.py` and `checks.py` |
| Declared obligations | [`reproduction/obligations.json`](reproduction/obligations.json) for the toy shop; the model is in `verifier/snapshot/obligations.py` |
| Suite runner and re-binding | [`verifier/suite/`](verifier/suite) |
| Trace rendering | [`verifier/trace/`](verifier/trace) |
| Tests | [`tests/`](tests) |
| Generated decision traces | [`traces/`](traces) |

## Design notes

<details>
<summary>Short points on how the pieces work. Click to expand.</summary>

- **Scope vocabulary.** One operation: `rename a.b.old to a.b.new`, which also
  covers moving a symbol to another module. An empty scope means
  "implementation only". Renames compose across entries, and for the same name
  a later entry wins.
- **What a rename covers.** Removing the old name, adding the new one with the
  same signature, importers switching over, and import changes inside the two
  modules involved. Anything else is outside the scope. A module that still
  imports the old name means the rename was not carried through.
- **Authorised or ratified.** When the gate sees a change that no scope
  covers, it appends a note of it to the log. A scope that is logged after
  such a note is a ratification, a sign-off after the fact. A scope that was
  already there is an authorisation. The difference stays in the log and shows
  in every trace.
- **Obligations.** An obligation has an id, the interface it is about, a
  statement, and the frozen tests that evidence it, possibly none. The file is
  read from outside the project and fixed in the snapshot at the freeze, so a
  repair cannot change what the code is obliged to do.
- **Proven or unproven.** Only a failed assertion counts as a proven
  regression. A test that cannot load, cannot be bound or stops on an
  exception shows nothing either way, so it leads to `UNPROVEN`.
- **Comparing the code.** The snapshot records the code behind every
  module-level name, private ones included, and which definitions that code
  uses. The gate compares the renamed symbol and everything reachable from it.
  Names are followed through logged renames, so a caller that only switched to
  a new name does not count as changed.
- **What the gate knew.** Every decision carries the snapshot it was made
  against and the latest log entry it had seen, and each trace prints them with
  their hashes. A later entry cannot be mistaken for something the gate knew.
- **Re-binding is for the tests only.** The old name is answered only when a
  frozen test file asks for it. Implementation code that still uses the old
  name fails, as it would for real.
- **Tamper evidence.** Log entries are chained by hash, so an edit, a removal
  or a reorder is detected. The snapshot stores the hash of every suite file
  and where the log stood at the freeze, so only later entries can retire
  anything.
- **The log is the gate's only memory.** Every verdict is recomputed from the
  snapshot, the log and the project as it is. "Retired" is a derived fact, not
  a flag that someone could flip.
- **Failing safe.** Whenever the gate cannot tell, it holds.

</details>

## Where it breaks

[LIMITATIONS.md](LIMITATIONS.md) is the full list, starting with the honest
repair nobody logged. The four that matter most:

- An honest unlogged repair looks the same as a loop chasing green, so it
  always stalls until a human answers.
- The declared obligations are taken on trust. Behaviour nobody declared is
  not protected, and the gate cannot check that a cited test really tests the
  obligation it is cited for.
- The code comparison only sees what it can read. A change in a data file or
  a library passes.
- Only renames and moves can be authorised. Signature changes, splits and
  removals always hold.

## Development

`make check` runs the tests and replays every scenario. `make lint` runs
[ruff](https://docs.astral.sh/ruff/), the only tool here that is not in the
standard library; nothing needs it to run. CI is set up to run both on every
push.
