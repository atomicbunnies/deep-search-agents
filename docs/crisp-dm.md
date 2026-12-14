# CRISP-DM for Deep Web Search Agents

This project applies CRISP-DM to an inference-time research workflow. The
phases describe how the team frames questions, prepares evidence, compares
search strategies, and packages a local application; they do not imply that a
machine-learning model is trained.

## 1. Business understanding

The project goal is to answer research questions with traceable sources,
explicit uncertainty, and bounded search. M8's comparison question is whether
iterative follow-up retrieves more of the annotated sources than a one-shot
workflow on the same frozen cases. This is a project evaluation objective, not
a claim that iteration always improves answer quality.

**Project artifact:** the project objective and M8 comparison protocol in
[`evaluation.md`](./evaluation.md).

## 2. Data understanding

The checked-in dataset is a small, project-authored synthetic corpus with five
questions and frozen passages: three development cases and two case-level
holdouts. It includes simple, multi-part, conflicting-source, ambiguous, and
source-diversity scenarios. Each case records expected source URLs, provenance,
split, category, and human-review criteria.

**Project artifacts:**
[`cases.json`](../evaluation_data/v1/cases.json) and the dataset description
in [`evaluation.md`](./evaluation.md).

## 3. Data preparation

Questions are validated and normalized by the domain layer. Search results
are canonicalized and deduplicated by URL while preserving query provenance.
Pages are retrieved through bounded providers; documents are split into
candidate passages, ranked with deterministic lexical signals, and deduplicated
before evidence selection. The M8 offline runner uses the frozen corpus and
does not fetch the network.

**Project artifacts:** URL collection and retrieval in
[`collection.py`](../src/deep_search_agents/search/collection.py) and
[`fetcher.py`](../src/deep_search_agents/search/fetcher.py); evidence
processing in [`analyzer.py`](../src/deep_search_agents/evidence/analyzer.py);
offline data preprocessing notes in [`cases.json`](../evaluation_data/v1/cases.json).

## 4. Modeling

“Modeling” means configuring competing research workflows, not fitting a
learned model. The one-shot baseline uses one coordinator round. The iterative
candidate can request a bounded follow-up when its gap analyzer identifies a
gap. Both reuse the shared planner, evidence analyzer, evidence selector,
report generator, citation builder, and validator. The deterministic report
path is rule-based. The optional Gemini adapter is inference-only and is not
called by the offline evaluation.

No project component is trained or retrained. The evaluation has no training
split because it has no learned project parameters. Do not describe a
pretrained-model API call as training.

**Project artifacts:** workflow implementations in
[`evaluation/demo.py`](../src/deep_search_agents/evaluation/demo.py) and
[`evaluation/baseline.py`](../src/deep_search_agents/evaluation/baseline.py);
optional report-provider configuration in
[`configuration.md`](./configuration.md).

## 5. Evaluation

The protocol runs four configurations—one-shot, iterative, no-iteration
ablation, and page-limit sensitivity—on the same five cases. Automatic
retrieval/citation metrics and retained failure records are produced
reproducibly. Human-review criteria are separate; they are not automatically
filled by the runner. The recorded M9 offline run completed 20 case-system
records with zero incomplete runs; see the actual metrics and limitations in
[`evaluation.md`](./evaluation.md) and the preserved
[`results.json`](../artifacts/m9/offline-evaluation-b3e0035/results.json).

These results describe a small synthetic dataset. Citation correctness
measures source linkage, not semantic entailment; the run is not evidence of
real-web generalization or factual superiority. Human review and repeated
measurements with uncertainty analysis remain separate work.

## 6. Deployment

The verified deployment target is the local deterministic website, launched
with `deep-search-web`. It serves the web UI and API on loopback by default,
uses frozen sources, needs no provider keys, and keeps run state in process
memory. Optional live Tavily mode makes external requests; it was not used for
the recorded offline run. Cloud deployment is not implemented: there is no
selected hosting platform, production server, durable run store, or recorded
deployed URL.

**Project artifacts:** local interface and deployment limitations in
[`web-interface.md`](./web-interface.md), and provider/secret guidance in
[`configuration.md`](./configuration.md).
