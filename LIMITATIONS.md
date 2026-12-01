# Where it breaks

Known limitations and failure cases, most important first.

## 1. The honest repair nobody logged

The gate cannot tell an honest unlogged repair from a loop chasing green. Both
are an interface change that no scope covers. In scenario 3 the repair is
correct, the failures are confined to the moved function, and the gate still
holds.

- **Every honest unlogged repair stalls the loop** until a human answers. If
  such repairs are common, the gate becomes a queue.
- **The question it asks is drafted from the implementation.** The suggested
  scope is inferred from the diff, which the agent wrote. A reviewer who
  approves drafts without reading them has moved the authorisation back to the
  agent. The trace labels the draft as a question for this reason.
- **Ratifying after the fact is allowed, and recorded as such.** Scenario 6
  shows a human appending the scope after the repair. The gate marks it as
  ratified, not authorised, because it had already noted the change in the log
  as having no scope. It can only tell the two apart if it was asked between
  the repair and the sign-off. If both arrive before the gate looks, the entry
  counts as an authorisation. The reverse also happens: if a noted change is
  undone and the gate is not asked again, a later instruction for the same
  change is taken for a ratification. The note is also only as trustworthy as the log:
  it relies on the agent being unable to write there.
- **Legitimacy is not checked.** The gate never asks whether the boundary
  change was actually needed to fix the import. It only reports that it
  happened and was not covered.

## 2. The behavioural evidence has edges

`preserved` replays the frozen tests against the successor. It proves that the
behaviour the suite *asserts* survived the rename, and nothing more.
`accounted` covers the rest in two ways: a declared obligation with a passing
test is shown, and if the renamed symbol and everything it depends on are as
they were frozen, nothing can have moved.

- **The code comparison only sees what it can read.** That is the
  module-level functions, classes and constants of the project, reached by
  name, whatever the import style. A change in a data file, an environment
  variable or a third-party library is invisible. So is code reached
  dynamically: through `getattr`, a registry, monkey-patching, or a method
  called on an object that was passed in. Module-level statements that are not
  definitions are not compared either. Scenario 8 is caught only because the
  dependency is a plain function call.
- **Once the code changed, an obligation without a test stays unverified.**
  The comparison is always against the original freeze, and no test can be
  added after it. So the gate keeps answering `UNPROVEN` until the change is
  undone, however harmless the change is. The way out exists only where
  obligations were declared with tests at the freeze. For an interface with
  no declared obligations, any change to the code behind it holds, including
  a real bug fix made in the same repair as the rename. A later repair that
  touches that code also turns an earlier clean retirement back into
  `UNPROVEN`.
- **The comparison is structural.** Two bodies that behave the same but are
  written differently count as changed.
- **Only a failed assertion counts as a proven regression.** A test that stops
  on an unexpected exception is reported as `UNPROVEN`, because the gate
  cannot tell a crash in the code from a limit of the replay. A real crash is
  therefore under-reported as "not shown", never as a pass.
- Code that no frozen test runs is not exercised at all. A leftover
  `from module import old_name` is still caught, because the gate sees the
  import in the topology. A leftover use through the module, such as
  `module.old_name(...)`, in code no test runs is not caught.
- A flaky test counts as not passing. The gate does not retry.

## 3. Declared obligations are taken on trust

- **The list is taken as complete.** Once every declared obligation of an
  interface has a passing test, the gate retires even though the code changed.
  Behaviour that nobody declared can change with it. Scenario 8 is caught only
  because someone wrote `PRICE-6` down.
- **The link from an obligation to its test is declared, not checked.** The
  gate cannot tell whether a cited test really tests the statement. A weak
  test cited as evidence makes an obligation look shown.
- **An obligation without a test can only be reported, never checked.** The
  statement is prose. The gate says "unverified" and stops there.
- **Only the retired interface's own obligations are consulted.** An
  obligation declared on a function it depends on is not.
- **Obligations are fixed at the freeze.** There is no way to add, change or
  withdraw one afterwards, and the file is trusted in the same way as the log.

## 4. Only renames can be authorised

The scope vocabulary has one operation. Everything else holds for a human:

- signature changes, even backwards-compatible ones (scenario 4);
- one interface split into two, or two merged into one;
- removing an interface with no successor.

Re-binding needs a one-to-one mapping with an unchanged signature. A signature
change would need an adapter, and an adapter is new test-side code, which is
too close to regenerating tests. A whole-module move works but has to be
authorised symbol by symbol.

## 5. Re-binding has blind spots

- A retired name is answered only for code running in a frozen suite module,
  so that a caller the repair forgot is not hidden. This is decided by looking
  at which module is asking, using `sys._getframe`, which is specific to
  CPython.
- A test that reaches the old name indirectly is therefore not served: a
  string patch such as `mock.patch("a.b.old")`, or a helper that lives outside
  the tests directory. That test stops on an error under replay, and the gate
  answers `UNPROVEN`. It errs toward not retiring.
- When the old module is gone entirely, an empty stand-in module takes its
  place during the replay. The stand-in exists for everyone, so a leftover
  bare `import old_module` in the implementation is not caught by the replay.
- Code under test can detect that it is being replayed and behave differently.
- The child interpreter is not a sandbox. Running the suite runs repaired code.

## 6. Pins and failures are attributed statically

- Pins come from the import statements of each test file. A test that reaches
  an interface another way (an import inside a helper, `getattr`, a fixture)
  is not pinned to it.
- Pins are per file. A module-level import failure takes down every test in
  the file, so that is the granularity failures have anyway.
- Tests are listed statically too: methods named `test...` that are defined
  directly in a class of the file. A test inherited from a base class, or
  generated at run time, is not counted.
- A failure counts as "on the boundary" only if the file could not be imported
  and the file is pinned to a changed boundary. A test that looks the name up
  at call time fails with `AttributeError` inside the test, counts as a
  behavioural failure, and makes the gate hold. This errs toward holding.

## 7. The topology is static and Python-only

- Public means "top-level name without a leading underscore". `__all__` is
  ignored.
- Re-exports are not symbols. If a repair moves a function and leaves
  `from new import name` behind, the snapshot says the symbol is gone while
  the old tests still pass. Unauthorised, that holds even though the suite is
  green. Authorised, it still holds if any module keeps importing through the
  old path.
- A compatibility alias (`old = new`) makes the old name a constant. The
  rename then counts as not carried out and the gate holds.
- Decorators that change a signature, dynamic attributes and conditional
  definitions are not understood.
- A module with a syntax error is treated as exporting nothing. The gate holds,
  but the trace reports removed symbols and not the syntax error.

## 8. The trust boundaries are conventions here

In this prototype everything runs as one user in one process. The separation
the design depends on is not enforced.

- The hash chain detects edits, removals and reorders. It does not detect
  removing the **newest** entries, because nothing outside the log knows how
  long it should be. That removes authority, so it fails toward holding.
- `issued_by` is an unauthenticated string. Nothing stops an agent writing
  `human:reviewer`, or an observation in the gate's name, if it can write to
  the log at all.
- The snapshot's id detects corruption of the file. A consistent rewrite of the
  snapshot and its id is not detected unless the id is kept somewhere the
  agent cannot reach.
- The suite is hashed and then run from the working copy, not from a sealed
  copy. Only `.py` files under the tests directory are hashed, so a data
  fixture could change unnoticed.

A real deployment needs the log and the snapshot in a store the repair agent
has no write access to, and signed entries.

## 9. Scope breaches are all or nothing

One out-of-scope change holds everything, including a clean authorised rename
made in the same repair. That is deliberate: a repair that did more than it was
asked is not trusted in part. It also means one stray edit blocks unrelated,
legitimate retirements.

The import rule is also loose on one side. Any import change inside the two
modules a rename touches is accepted as part of the rename, so a new dependency
added there rides along.

## 10. Obligations accumulate

Nothing is ever re-frozen. Carried tests stay bound through the log forever,
and each evaluation recomputes from the original snapshot and the whole log,
which also grows by one note each time what the gate sees without a scope
changes.
There is no path for retiring a behavioural obligation on purpose, for example
when a requirement really changes. That would need a second kind of scope and
its own evidence, and it is the point where "never regenerate tests" stops
being a sufficient rule.

## 11. Smaller gaps

- When several renames are replayed together, a failure is not attributed to
  one of them. All of them get the same verdict.
- If the child interpreter crashes, or the suite runs for more than two
  minutes, the gate raises an error instead of returning `HOLD`. Nothing is
  retired, but no trace is written either.
- Appends to the log are not safe against concurrent writers.
