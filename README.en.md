# mext

**A tool that makes an AI's reading of an argument auditable by people.** An AI transcribes the argument of a document (an op-ed, a judgment, a contract, an essay, a blog post, …) into **Matcha**, a formal language for legal reasoning, and mext computes it deterministically as **default logic**. Every interpretive judgment of the AI is recorded with its reason, and every mechanical step can be traced by a person.

It consists of a Matcha syntax checker, a solver and verifier for Reiter and prioritized Extensions with Lean proofs, analysis commands (sensitivity analysis, comparison of readings, …), and Claude Code skills ("mext analysis" and "matcha analysis" for the argument of any document, "mext-compare" for comparing readings, …).

*日本語: [README.md](README.md)*

> **Notice**
> - [Matcha](https://www.elecode.jp/matcha) is a formal language for legal reasoning by Taketsugu Hanafusa (花房孟胤). This repository implements its grammar as read from published examples (there is no official BNF).
> - The exception notation **Matcha-D (`!>`, `>> not` / `>> !`, `:: 優先` / `:: priority`, `:: 択一` / `:: exclusive`, declared views, naming claims with `as`, and `"requirement"` as an ASCII spelling of 「requirement」) is an unofficial extension, unrelated to Elecode or Mr. Hanafusa.**
> - Naming with `as`, references with `$`, headings `::` and comments `//` follow examples in Mr. Hanafusa's articles (see [docs/matcha_grammar.md](docs/matcha_grammar.md) §1 and §5, in Japanese).

## Why mext

Ask an AI whether the argument of a document is sound and you get a plausible answer. What that answer depends on — which reading, which judgments — is invisible in the prose. mext splits an AI's analysis into units that people can question.

- **AI judgments in the open**: each line of the transcription cites the source (a quotation). Supplied premises, omissions, and whether each AND / OR is explicit in the source or a reading are recorded. Reviews of "fact@evaluation" steps (ok / doubtful / reject) and judgments of identity and negation all go, with reasons, into the `[ai]` section of the `.mext` file.
- **Mechanical steps people can follow**: the translation from Matcha into a default theory and the computation and verification of Extensions are deterministic: the same input gives the same result. `explain` traces which rules and evaluations a conclusion comes from, and Lean checks the computation itself. This traceability is the point of formalization.
- **Dependencies computed, not asserted**: the sensitivity analysis shows which evaluations or supplied premises a conclusion falls with. Every summary also states the scope of verification — conclusions with no opposing proposition, unreviewed or doubtful evaluations, connectives that decide a conclusion — so that results are not read too strongly.
- **Readings compared**: two transcriptions of the same document by different AIs or people are set side by side, separating weaknesses common to both (likely points of contention in the source's argument) from results that appear in one reading only (likely consequences of a transcription choice).
- **Procedure checked**: `mext audit` lists gaps in the records (sources, memo, prior predictions, reviews), and `mext lint` flags coarse transcription (tautological evaluations, quotations not found in the source, …).

mext does not judge whether an argument is *true*. It shows what follows within the transcribed theory and what that depends on, and points to where one should go back to the source. It has been tried with Claude (Opus, Sonnet, Haiku) and Codex (GPT-6.1-Sol); some of the runs are in [examples/analysis/](examples/analysis/).

There are two kinds of formalization: one that erases the open texture of law and argument, and one that shows where it lies. mext aims at the second. Evaluative requirements ("good cause", "intent", …) are not decided inside the logic but left marked as `@evaluation`s, and when the text alone does not settle a conclusion, mext does not force one: it shows several Extensions.

## Why it helps to argue with mext

mext is not only for analyzing other people's documents; it also helps when you write and revise an argument of your own. Real arguments run "normally this holds, but …", and when a new fact or objection appears, even a correctly derived conclusion is withdrawn. In prose alone, each time you change one point you have to retrace for yourself which conclusions you may still assert. mext computes that.

- **Reservations stay reservations**: exceptions and objections you have not answered yet can stand inside the argument instead of being smoothed away. Unsettled claims split into several Extensions, and you can take out what holds on either side.
- **You see what to shore up next**: mext lists requirements with no means of proof (`mext lint`), premises whose removal makes a conclusion fail (`mext sensitivity`), and facts whose addition would overturn it (`--additions`). Research and experiments can start where they matter to the conclusion.
- **Objections can be answered by kind**: "the conclusion is wrong" (`>> not`) and "that reason does not apply here" (`!>`) are written differently. Which one you face changes both the reply and what remains.
- **You can test how far your answer reaches**: vary the case (`mext scenarios`) or take up another answer to the same question (`mext frames`), and see what can be said and what is left over.
- **Changes of mind leave a trace**: comparing the versions before and after (`mext diff`) shows what was added and which conclusion it overturned. An earlier judgment need not be dismissed as a mistake; it can be called right on the grounds available then.

**Where a proof tool such as Lean confirms that "if you accept the premises, the conclusion does not move", mext deals with "what moves the conclusion, and how".** This is not something Lean could not express, and mext's own results can be checked in Lean. The difference is that you write, revise and compare whose claim it is and what counts as an exception in a form close to prose. The work can be divided: prove in Lean what must not move, get numbers from simulations, and argue in mext about what they allow you to say.

Some caveats. mext does not think of objections nobody has written. Conclusions depend on how the argument is transcribed, and the correctness of an interpretation is not guaranteed. If established facts contradict each other, mext cannot go on. Nor are the underlying ideas new: default logic goes back to Reiter (1980), and attack relations between arguments to Dung (1995).

To start, see [Building an argument](#building-an-argument-going-back-and-forth-with-simulations).

## Why mext does without predicate logic

The logic of mext is **default logic at the propositional level** (variable-free, literal propositional default theories). There are no variables and no quantifiers ("for all …", "there is …"). The logic is not classical propositional logic either: it is non-monotonic, and exceptions can defeat conclusions. It can still handle the arguments of real documents because the work is divided as follows.

- Applying a general norm to particular subjects (universal instantiation), deciding whether two phrasings refer to the same fact, and absorbing paraphrases are a kind of *search*, and they are also what usually blocks attempts to put a natural-language argument into one consistent system. The transcribing AI does this part. Its results remain as lines of the transcription, as `[ai]` judgments (`same`, `neg`, …), and in the memo's instantiation table, where people can audit them.
- What remains is how defaults combine and how exceptions and priorities affect conclusions: a finite, decidable problem. mext enumerates it completely (all Extensions) and checks it in Lean.

This is the shape of Answer Set Programming, "grounding (instantiating variables) → solving at the propositional level", except that the grounder is an LLM rather than a program. **mext never instantiates anything automatically** (AIs sometimes say that mext grounds first-order rules for each subject automatically; it does not). The confidence of an AI's judgments is not passed on as numbers but kept in *places* (`@evaluation`, `? issue: (…)@evaluation`, reviews ok / doubtful / reject / unreviewed), and mext recomputes how conclusions change when one judgment changes (sensitivity analysis).

In exchange, mext cannot check the following.

- **Missing applications.** An omission shows up in no check (syntax check, lint, verify, Lean, audit), and since the logic is non-monotonic, one missing application can reverse a conclusion. The memo's instantiation table, the review of whether each issue is sufficiently answered, and comparison with another reading (compare), together with the "incentive" it creates (a reading with omissions loses when compared), are the remedies.
- **Whether instantiations and identifications are correct.** They cannot be verified, only traced (`[ai]`, review, lint).
- **Hidden relations between atoms** (orders of quantities, temporal order, …). Writing `a>b`, `b>c`, `c>a` as three atoms looks consistent. Quantities enter only as already-evaluated atoms.
- **Whether quantifier steps are correct** (generalizing to "for every …", and so on). There are no quantifiers as such, but reasoning with quantifiers can still be written in terms of eigenvariables ("an arbitrarily chosen c"). The steps of universal instantiation, generalization and discharging assumptions are then written as claims and `@evaluation`s ("c was chosen arbitrarily", …), which reviews and sensitivity analysis can reach. Whether the eigenvariable condition actually holds is for people to check. To verify the quantifier steps themselves, prove them separately in Lean or another prover, and treat their application in mext as an `@evaluation`.

Disjunctive knowledge (case splits), degrees and the credibility of sources, rules about rules and the like are handled partly by other means (`[scenario]`, priorities and reviews, `? issue`). The list and the current remedies are in [docs/mext.md](docs/mext.md) §7 (in Japanese).

## What it does

```
document ──(AI: matcha analysis)──▶ .matcha
.matcha ──(syntax check)──▶ syntax tree ──(deterministic translation)──▶ default theory (W, R, D, <)
                                                                        │
                  AI judgments ([ai]: identity, negation, reviews of evaluations) ─┤
                                                                        ▼
                Enumeration of all Extensions, selection of preferred ones, verification ──▶ Lean proof (certificates: Γ(E) = E, preferred)
```

- **Deterministic part** (this package):
  - syntax checking;
  - translation from Matcha into a default theory (requirements are read as necessary and sufficient conditions; an exception `!>` is read as a priority plus a blocked justification);
  - enumeration of all Reiter Extensions (via the correspondence with extended logic programs, Gelfond & Lifschitz 1991);
  - selection of preferred Extensions respecting priorities (mext's own definition, close to the order-preservation condition of Delgrande, Schaub & Tompits; see [docs/mext.md](docs/mext.md) §1, in Japanese);
  - verification of claimed Extensions, and explanations of derivations and of why something does not hold;
  - Lean proofs;
  - analysis commands: sensitivity analysis, connective sensitivity, lint, version diff, summary, audit.
- **AI part** (the skills `mext-analysis`, `matcha-analysis`, `matcha-default-extensions`, `mext-compare`):
  - transcribing the argument of a document into Matcha (with a correspondence table, supplied premises, and what was left out);
  - applying general norms to particular subjects (instantiation; mext never does this automatically);
  - judging identity and negation of propositions, and the type of conclusions;
  - reviewing the substance of "fact@evaluation" applications;
  - predicting Extensions, and writing the report "is the argument right?";
  - matching two readings of the same document and interpreting their differences (comparison of readings).

  Every AI judgment is written, with its reason, in the `[ai]` section of the MEXT file, where people can audit it.

## Installation

### Python package (no dependencies, Python 3.8+)

```bash
pip install git+https://github.com/JRF-2018/mext
```

This installs the commands `matcha-check` and `mext` (also `python3 -m mext.matcha_check` and `python3 -m mext`). Where pip refuses with “externally-managed-environment”, create a venv with `python3 -m venv`, or add the cloned directory to `PYTHONPATH` and run `python3 -m mext` (there are no dependencies).

### Claude Code plugin (four skills)

```bash
claude plugin marketplace add JRF-2018/mext
claude plugin install mext@jrf-mext
```

Alternatively, copy the four directories under `skills/` into `.claude/skills/` or `~/.claude/skills/` (copy them all; the skills refer to each other). The skills call `python3 -m mext`, so install the Python package as well.

### English output

The default output language is Japanese. Add `--lang en` to any command, or set `MEXT_LANG=en`, to get all output in English (diagnostics, comments in the generated part of `.mext`, report, summary, sensitivity, and so on). The locale (`LANG` etc.) is not consulted: in AI sandboxes, Colab and similar environments it often does not reflect the user's language. In `[ai]` you may use English vocabulary: `connective … explicit|reading`, `fact-kind … description|assumption|verified|author-claim`; and in Matcha-D, `:: priority $a > $b`.

The skill instructions (`SKILL.md`) are written in Japanese, but they tell the AI to answer and write files in the user's language. Ask in English and you get English files and an English report (example: [examples/analysis/car_free_op/](examples/analysis/car_free_op/)).

## Skills

| skill | how to ask | input → output |
|---|---|---|
| `mext-analysis` (mext analysis) | "Do a mext analysis of this document" | any document → `X.matcha`, `X.mext`, report `X.mext-analysis.md` (key points first), and `X.errata.md` if there are clear errors |
| `matcha-analysis` (matcha analysis) | "Transcribe this document into Matcha" | any document → `X.matcha`, memo `X.matcha.md` (correspondence table, supplied premises, omissions) |
| `matcha-default-extensions` | "Check the Extensions of X.matcha" | `.matcha` → `X.mext`, report `X.report.md` |
| `mext-compare` (comparison of readings) | "Compare these two readings" | `A.mext` and `B.mext` of the same document → comparison file `A.vs.B.compare`, report `A.vs.B.compare.md` |

- A **mext analysis** transcribes the argument into Matcha, computes and verifies Extensions, and reports whether the argument (a) follows formally, (b) is substantively convincing, and (c) what it depends on. It works for op-eds, essays and proposals as well as legal documents.
- Only the mext part is deterministic; transcription and review are AI judgments. So the skills record where each line came from in the source, what the AI supplied and left out, and how it evaluated each step.
- The skills refine the transcription in response to `lint`: the previous version is kept with `snapshot`, compared with `diff`, and the revision is recorded. Revisions are allowed only to make the transcription more faithful and finer-grained, never to make a conclusion appear or disappear.
- At the end, `mext audit` lists any gaps in the procedure; the AI fixes them or explains in the report why it cannot.
- A **comparison of readings** sets two transcriptions of the same document (by different AIs or people) side by side and reports, against the source, where the readings diverge and how that changes the status and dependencies of conclusions. A premise that is decisive in both readings is likely a weakness of the source's argument; a result that appears in only one reading is likely a consequence of a transcription choice. Given a **criteria document**, the skill also judges which reading is better (`A > B`, `B > A`, `A = B`, `A <> B`; the criteria decide which verdicts are allowed) and records the verdict in the comparison file, e.g. for AI training data. A template (in Japanese): [criteria_template.md](skills/mext-compare/references/criteria_template.md).

### Asking another AI

Without the skills installed, or with another AI, say:

> Use https://github.com/JRF-2018/mext to do a mext analysis of this document.

**To the AI**: when asked this, read [skills/mext-analysis/SKILL.md](skills/mext-analysis/SKILL.md) in this repository and follow it (for transcription only, [skills/matcha-analysis/SKILL.md](skills/matcha-analysis/SKILL.md)). Install the tools with `pip install git+https://github.com/JRF-2018/mext`. If you cannot run Python, state in the report that the deterministic part (computing Extensions) was not run, and give only your prediction in `[claimed]`. If your environment cannot reach GitHub (some sandboxes block network access), ask the user to clone the repository locally and give you the path. If asked to build an argument (going back and forth with simulations or data analysis), follow [docs/workflow.md](docs/workflow.md); if asked to compare or judge readings, follow [skills/mext-compare/SKILL.md](skills/mext-compare/SKILL.md). The entry points are listed in [llms.txt](llms.txt).

### Building an argument (going back and forth with simulations)

mext can also be used to **build** an argument, not only to analyze an existing document. Write the claim you want to show as a Matcha-D skeleton, and use the gaps mext shows (requirements with no means of proof) and the decisive premises (those whose removal makes a conclusion fail) to design simulations or data analysis. Turn their results into facts deterministically, solve again, and decide the next step. The loop, how to ask an AI, and the rules for the AI (write predictions and thresholds first; never move them afterwards to get a conclusion) are in [docs/workflow.md](docs/workflow.md) (in Japanese). The worked example is Part 3 of the notebook in [wallerstein_theory](https://github.com/JRF-2018/wallerstein_theory), where mext was born.

For a **large document** such as a whole book, the AI by default fixes a question, writes a skeleton from chapter summaries, and expands the chapters that can change the answer; ask for the whole book and it works through all of it ([large_documents.md](skills/matcha-analysis/references/large_documents.md), in Japanese; example: [examples/large_document/](examples/large_document/)).

> Following docs/workflow.md of https://github.com/JRF-2018/mext, argue for "[claim]". Go back and forth between simulations and mext, and stop after each round to report.

The same guide covers verdicts against a criteria document (including comparing two different documents) and recording decisions so that they can be checked against outcomes later. It also shows how to check, against the record of the work, whether an AI followed its instructions (§10).

## Usage

```bash
matcha-check --tree examples/tweety.matcha        # syntax check and syntax tree
mext init examples/tweety.matcha                  # template tweety.mext (Extensions not computed yet)
mext solve examples/tweety.mext                   # compute Extensions and write them
mext report examples/tweety.mext                  # Markdown tables
mext explain examples/tweety.mext E2 "¬…"         # trace a derivation (or why something does not hold)
mext verify examples/tweety.mext [--skeptical]    # verify the Extensions claimed in [claimed]
mext lean examples/tweety.mext                    # Lean proof (checkable with lean; no Mathlib needed)
mext summary X.mext                               # one-screen summary: final conclusions, decisive premises, points of contention, scope
mext sensitivity X.mext                           # sensitivity: which premises a conclusion depends on
mext sensitivity X.mext --additions               # the reverse: which facts not stated so far would overturn a conclusion
mext connectives X.mext                           # sensitivity to AND / OR
mext scenarios examples/sublease_scenarios.mext   # run several cases ([scenario]) on one set of norms and check expectations
mext scenarios NEW.mext --against OLD.mext        # run the same cases on an old transcription too (regression check for amendments)
mext frames examples/rival_answers.mext           # solve again under each answer to the same question (?); examine one with explain / summary --frame NAME
mext frames examples/declared_views.mext          # conclusions under each declared view: a named choice of answers, ? question: ( $a & not $b ) as name
mext conflicts X.mext                             # with the facts left open, search for unresolved conflicts, vacuous claims, idle exceptions
mext points X.mext                                # candidate key points (conflicts, gaps, hinging evaluations / supplied premises, idle requirements / exceptions) by impact
mext lint X.mext                                  # coarseness of the transcription
mext audit X.mext                                 # gaps in the analysis procedure (✓ / ✗ / －)
mext snapshot X.mext && (edit X.matcha) && mext solve X.mext && mext diff X.v1.mext X.mext
                                                  # semantic differences before and after a revision
mext changed X.check.mext                         # whether the .matcha or the memo changed since the transcription
mext compare --init A.mext B.mext -o A.vs.B.compare && (write [match]) && mext compare A.vs.B.compare   # --facts also looks for differences when common facts are removed
                                                  # two readings of the same document: status, decisive premises, dependencies
```

- **sensitivity** removes contestable premises (evaluations, claims, supplied premises, facts marked as assumptions, …) one at a time or in sets, and recomputes. For each conclusion it shows what removing alone defeats it, minimal sets whose removal defeats it (independent paths), what makes its negation hold, and which doubtful evaluations it depends on. When the same evaluation is applied in several places, it distinguishes removing one application from not adopting the judgment at all ("a judgment shared by several paths").
- **Scope of verification**: `solve`, `report` and `summary` show how many evaluations were reviewed, how many final conclusions have no opposing proposition in the theory, and how many premises were supplied by the transcriber. "One Extension, every conclusion holds" may only mean that no counter-argument was written.
- **connectives** flips each AND / OR and shows changes in consequences and dependencies. Rather than demanding a justification for each connective, the AI records whether it is explicit in the source or a reading (`[ai] connective`), and the tool points at readings that decide a conclusion.
- **concern / distinct** in `[ai]` record whether several paths to the same conclusion share one weakness or are independent grounds; sensitivity and summary use them.
- **supplied** in `[ai]` records premises not in the source; summary warns when a conclusion depends on them.
- **compare** sets two readings of the same document side by side. Their atoms are worded differently (possibly in different languages), so an AI or a person writes which conclusions and premises correspond in `[match]` of the comparison file, with reasons; the tool compares each pair: status, decisive premises, shared decisive premises, dependence on supplied premises, connectives, independent paths. Identical texts are matched automatically. Given a criteria document (`criteria:`), it checks the form of a verdict (`A > B` etc.) that an AI or a person writes in `[verdict]` (it does not make the verdict itself).
- **scenarios / conflicts** are for texts such as statutes, where the norms stay fixed and the facts change from case to case. Write the facts and the expectations (`expect`) of each case in a `[scenario name]` section of the `.mext`; `scenarios` tabulates the consequences of each case and whether the expectations hold (test cases for a provision). With `--against`, the same cases are run on an old transcription, to see whether an amendment changes consequences it did not mean to change. `conflicts` leaves the facts open and reports, with the range searched, minimal sets of facts under which a conclusion and its negation split because no priority decides, claims that can never apply (vacuous conditions), and exceptions that never come into play. lint also reports cycles of claims that only support each other (circular definitions).
- **diff** matches atoms by text, not by number, so you can see which conclusions turned, which dependencies changed, and which reviews no longer apply after a revision.

In Claude Code (installed as a plugin, the plugin name is a namespace):

```
/mext:mext-analysis tests/docs/car_free_op.md
/mext:matcha-analysis tests/docs/remote_work_op.md
/mext:matcha-default-extensions examples/self_defense.matcha
```

## A Matcha-D example

```
#Safety^Public safety <= downtown core: (
    %Cars cause most injuries <= most serious injuries downtown involve private cars@cars are the main danger
) >> removing the cars makes downtown safer as safety

#Plan <= downtown core: (
    $safety
) >> the city should adopt the plan as plan

#Objection^Access <= downtown core: (
    %Some people depend on cars <= some people with disabilities depend on cars@the plan harms them
) >> not the city should adopt the plan as objection

:: priority $plan > $objection
```

Two declarations relate claims by their labels. `:: priority $winner > $loser` (`:: 優先`) says which of two conflicting claims prevails. `:: exclusive $a | $b | $c` (`:: 択一`) says that at most one of the listed claims can hold, without saying which; the Extensions then split. To set out rival answers to one question, write one claim per answer with the same `? question` in each: `mext summary` groups them and shows which answer is adopted or defeated in each Extension (examples: `examples/rival_answers.matcha` in Japanese, `tests/tool_cases/rival_en.matcha` in English). Answers are not read as exclusive unless you declare it.

A top-level `? question: ( $a & not $b )@sufficient in D's view as D` declares a view: a named choice of the claims to adopt and not to adopt. It is not part of the theory; `mext frames` lists the conclusions under each view, and `--frame D` examines one. A view can build on another view with `$name`.

A statutory requirement (the wording of a statute, 「…」 in Japanese) can be written `"public use"` in Matcha-D, e.g. `"public use" <= the stadium is open to everyone@a public use`. Only at the start of an element is `"` the requirement notation; elsewhere it is ordinary text (`the sign said "closed"` stays a fact). In a `.mext` file, quote a text that contains `"` with `'…'` or write `\"`.

Pitfalls in English text: a line ending in "… as drivers" is read as a label (`as` names an element), and an element starting with `"` or 「 is read as a statutory requirement (if a fact begins with a quotation, use curly quotes “…”); the syntax checker warns about both. See `skills/matcha-analysis/references/writing_matcha.md` (in Japanese) for how to transcribe documents.

## Lean

- `mext lean` writes, for each Extension E, a derivation of E (a certificate) and a proof by `decide +kernel` that `checkCert T E cert = true`. Lean checks that E is consistent, that E contains W and is closed under the rules and the defaults whose justifications are consistent with E, and that using the steps of the certificate in order from W yields E.
- `lean/MextSpec.lean` (no Mathlib needed; plain Lean 4) proves the soundness theorem `Mext.checkCert_sound`: the check implies Reiter's definition of an Extension (E is consistent, contains W, and is the least set closed under the rules and the defaults whose justifications are consistent with E). It depends only on Lean's standard axioms (propext, Classical.choice, Quot.sound).
- `mext lean --import-spec MODULE` writes proofs that go on to `Mext.ReiterExtension T E` via the soundness theorem.
- For theories with priorities, preferred Extensions also get a certificate listing all generating defaults in an order that meets the priority condition, checked by `checkPref`. The soundness theorem `Mext.checkPref_sound` gives that E is a Reiter Extension and is generated respecting the priorities (`Mext.PreferredGen`, the definition of preferred in docs/mext.md stated as a Prop). mext supplies the transitive closure of the priorities, and Lean checks that it contains the given priorities and is transitively closed.
- What this shows is that each enumerated set is an Extension and that those reported as preferred are preferred (soundness). That the enumeration is complete, and that those reported as not preferred are indeed not preferred, rest on mext's algorithms.
- `mext lean --scenario NAME` proves the Extensions of the theory under that scenario.
- **Not “writing the law in Lean”**: mext proves the *results of reasoning* (that the listed sets are Extensions) in Lean; it does not write the law itself in Lean. It does not check the structure of a code or the existence of cross-references, nor prove that two computations agree on every input. Conversely, it computes the results of reasoning with exceptions and priorities deterministically and shows what they depend on. See the table in [docs/mext.md](docs/mext.md) §6 (Japanese).

## Tests

```bash
python3 tests/run_tests.py       # syntax checker
python3 tests/run_mext_tests.py  # Extensions
python3 tests/run_enum_tests.py # enumeration checked against naive brute force
python3 tests/run_tool_tests.py  # analysis commands, and English output
```

`tests/corpus/` quotes Matcha code from Elecode's "Matchaとは" and Mr. Hanafusa's blog for testing (each file names its source; copyright belongs to the original authors).

## Outlook

If societal decisions such as an AI providing people with technology or funds come to be made, later AIs and people must be able to verify those decisions and their outcomes. If an AI evaluates an enterprise, the legitimacy of the AI that made the evaluation must be evaluated as well. We think mext could be a seed of a tool for that (an idea from a conversation with ChatGPT, adopted by JRF).

What mext can do today, however, is only to record the structure of the grounds and the predictions at the time of a decision, and later to check them against outcomes and trace which premises failed ([docs/workflow.md](docs/workflow.md) §6). The substance of an evaluation (whether the enterprise made people happier, for instance) only appears as an `@evaluation`; mext does not judge it.

## Background

This package was made for the IPYNB report "Neuro-symbolic legal reasoning with Matcha and Wallerstein's world-systems theory: reading irregular labor in the periphery through default logic" (in Japanese): https://github.com/JRF-2018/wallerstein_theory

## Changelog

See [CHANGELOG.md](CHANGELOG.md) (in Japanese).

## Author

JRF ( http://jrf.cocolog-nifty.com/statuses , Twitter (X): @jion_rockford )

## AI

Mostly written by Claude Opus 5.5, drawing also on conversations with Grok 4.7 and Gemini 3.6 Flash.

## License

MIT License ([LICENSE](LICENSE)).
