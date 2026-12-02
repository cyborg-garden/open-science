# A prediction is not a lead

## Who gets to test the model’s ideas?

A small group can now download a biological model, rank thousands of compounds, and send a shortlist to a laboratory or an automated facility. The tempting sentence is “we discovered a drug.” The omitted work is everything required to discover whether the ranking describes real biology.

CellGemma, Google DeepMind’s released model for predicting transcriptional responses, makes the distinction concrete. It also gives us a practical experiment to run: can independent groups turn the same model-generated shortlist into the same evidence?

My proposal is a **discovery commons**: many participants can generate and test bounded hypotheses, while shared quality control and independent replication determine which claims travel. The scarce infrastructure is not another ranking model. It is the means to distinguish a result from a convincing artifact.

## What CellGemma tests, and what it does not

CellGemma predicts how gene expression might change after a chemical or genetic perturbation. That is a prioritization problem, not a measurement of toxicity, efficacy, or patient benefit.

Continuous expression predictions also depend on an `ExpressionDecoder` fitted to a particular dataset and its processing conventions. The [official model card](https://gemma.ai/models/cellgemma/model-card.md.txt) states that applying a decoder to a new assay with different normalization requires retraining. A new assay is therefore not automatically a supported zero-shot setting, even if the language model produces a fluent list of genes.

The [technical report](https://storage.googleapis.com/deepmind-media/gemma/cellgemma-report.pdf) evaluates 32 split–dataset settings across different holdout regimes. Those are not 32 independent biological validations. Its prospective thyroid-cancer study is more relevant to the discovery question.

The investigators predicted responses for 15,000 compounds, narrowed the field through computational and practical filters, then selected five compounds from ten leads using target diversity, availability, and pathway interest. Three increased surface GPNMB in at least one tested cell line; two showed no discernible effect under the tested conditions. The same three enhanced GPNMB-directed CAR-T killing in selected contexts.

One result exposes the gap between a predicted marker and a desired function. In TPC-1 cells, NVP-BHG712 increased surface GPNMB but did not produce the same additional CAR-T benefit seen elsewhere. A molecule changed the measured marker without delivering the linked functional result in that context.

This is a useful proof of concept for prioritization. It is **not a 60% general hit rate**: five investigator-selected compounds are not an unbiased prospective denominator. It does not establish the causal drug target, healthy-tissue selectivity, animal efficacy, or patient benefit. The CAR-T assay belongs to the same study; it is a functional readout, not independent replication.

## What distributed groups have already demonstrated

“Community drug discovery” lumps together arrangements with different evidence and different dependencies. I compared four.

| Arrangement | What the published record demonstrates | What it does not establish |
|---|---|---|
| **Patient/nonprofit-directed research** | The ROADMAP survey recorded 94 nonprofit-supported repurposing projects. Twenty-three met its broad success definition: five FDA approvals plus 18 off-label uses with reported benefit. | This observational sample is not a 24.5% approval probability, nor proof that nonprofit direction caused the outcomes. |
| **Community-run wet labs** | Open Insulin documents genuine bioprocess research and community organization. Its public technical reporting describes expression and unfinished purification/processing work. | It does not demonstrate a finished, quality-assured insulin product or safe community manufacture. |
| **Distributed design with shared laboratories** | COVID Moonshot combined more than 18,000 designs with expert triage, synthesis, and structural/biochemical testing to produce a potent lead-like inhibitor. Drugit narrowed roughly 6,500 player designs to 19 candidates and experimentally confirmed one weak VHL binder. Eterna produced efficient, reversible RNA switches through repeated design and laboratory testing. | These are not institution-independent drug-discovery pipelines. The Moonshot lead was not an approved drug; Drugit’s binder was not a therapeutic; Eterna’s switches were not patient treatments. |
| **Remote automated laboratories** | A first-hand cloud-lab account describes real remote access to sophisticated execution. It also describes human operators, lost samples, difficult debugging, and constrained protocols. | Automation changes who operates the instruments and where they sit. It does not remove experimental QC or accountability. |

The pattern is **distributed contribution plus shared specialist infrastructure**. In this targeted review, I did not find a controlled comparison showing that community-plus-AI execution is cheaper, faster, or more clinically productive than conventional execution. Access is increasing faster than autonomy.

Shared infrastructure is what turns that participation into evidence.

## The prediction-to-evidence ladder

In the earlier [Pirate Pharmacy study](../democratized-medicine/), I argued that “made it” does not mean “safe to use.” Discovery has an earlier version of the same problem: “the model ranked it” does not mean “the biology works.”

I propose four labels for specific claims in specified biological contexts. They are my design proposal, not OECD categories or clinical certifications.

**0. Untested prediction.** Each candidate record carries the model and decoder versions, baseline and preprocessing, biological objective, candidate-selection rule, and applicable-domain limits. The comparison includes a simple baseline, and untested candidates remain visible so the selection denominator cannot be rewritten later. Agreement between two models is computational verification, not a biological replicate.

**1. Community lead.** The participating group prespecifies the experimental question, analysis, controls, and acceptance criteria, authenticates the biological system, screens for relevant contamination, and establishes compound identity and provenance. Genuine biological replication, not only repeated wells from one preparation, supports the claim: QC-passed activity in the stated assay, nothing broader.

**2. Replicated lead.** A second, independent site tests the locked claim under a shared protocol, using coded samples where feasible. Publish raw data, exclusions, deviations, failed runs, and negative results. A computational rerun does not qualify.

**3. Translational candidate (nonclinical).** Require replicated, mechanism-linked functional activity and evidence about model relevance, exposure, and selectivity appropriate to the claim. Where therapeutic selectivity matters, include healthy-tissue comparators. This label does **not** mean clinical readiness, safety, efficacy, or permission to dose anyone.

Each gate is a weakest-link judgment. Strong computational performance cannot compensate for unauthenticated cells; many technical wells cannot compensate for no independent replication; a marker shift cannot compensate for an absent functional result. I would not average these into a single trust score.

The vocabulary draws on established practices, especially the OECD’s 2025 [GIVIMP second edition](https://doi.org/10.1787/5ba6777b-en): authenticated and characterized test systems, contamination screening, reference and control items, prespecified acceptance criteria, applicability-domain limits, and between-laboratory reproducibility. The four labels and their order are the new proposal.

## What the commons would share

Rather than certifying laboratories in the abstract, a validation commons would share concrete experimental assets:

- characterized cell sources and reference materials;
- external identity, contamination, and analytical testing for groups that cannot run those checks locally;
- versioned evidence schemas and assay-specific acceptance criteria;
- preregistered candidate lists and selection rules;
- independent replication sites and coded-sample allocation;
- public raw results, including negatives and transfer failures;
- governance that keeps consent, permitted use, and donor privacy attached to human-derived materials.

Open assay results do not automatically make identifying genomic or cell-authentication profiles public; donor privacy and permitted use have to be built into the evidence schema from the start.

This also marks the boundary of the discovery labels. Sterile manufacture, toxicology, clinical trials, and pharmacovigilance require their own qualified systems. A replicated cell assay is not a medicine.

## The objection that matters

A commons can harden into another gatekeeper: reference materials and external testing cost money, standard assays can favor biology that is easy to measure, and locked protocols can exclude unusual but relevant models. A badge can recreate the false confidence the system was meant to prevent.

Answering that takes institutional design rather than “trust the standard.” QC access needs funding as shared infrastructure. Groups need room to bring justified alternative methods with their own validation, while recording biological context instead of forcing one universal protocol. Failures stay public, and a claim’s label expires when its materials or protocol change.

QC can make an experimental claim more trustworthy. It cannot make the model system biologically relevant by decree.

## Run the pilot before scaling the story

Start with one supported CellGemma task and one explicit biological objective. Before looking at experimental outcomes, freeze the model, decoder, preprocessing, ranking rule, simple baseline, assay acceptance criteria, and replication plan.

At least two independent sites should test the same candidate and control set, with coded allocation where feasible. Publish the full selected and tested denominators, all raw results, exclusions, failed runs, and between-site agreement or disagreement. Include an orthogonal functional readout where the claim requires a functional interpretation.

The pilot has two primary questions: **how well did the prespecified selection rule perform prospectively, and did the biological claims transfer between sites?**

If it produces only a compelling anecdote, an unmeasurable denominator, or agreement between computational reruns, it has not validated a discovery commons. If the sites disagree, that is a result about what must be standardized or about the claim’s applicability domain, not a public-relations failure.

A prediction becomes a lead through evidence someone else can inspect and reproduce. That transition is the infrastructure worth building.

---

## Sources and verification

This is a source-grounded design proposal, not a report of new wet-lab experiments. The literature review was targeted, not a systematic review. Bibliographic checks were run on 2 December 2026.

1. Google DeepMind. [Predicting transcriptional responses to diverse perturbations with CellGemma](https://storage.googleapis.com/deepmind-media/gemma/cellgemma-report.pdf), official technical report, and [CellGemma model card](https://gemma.ai/models/cellgemma/model-card.md.txt). **Official primary artifacts inspected directly; no DOI/Crossref record found, so not labelled structured-verified.** The 32-setting interpretation, prospective thyroid study, and decoder limitation above come from these artifacts. I did not reproduce the benchmarks or experiments.
2. Nijim S, Korsunska A, Zinski J, et al. [Rare Disease Drug Repurposing](https://doi.org/10.1001/jamanetworkopen.2025.8330). *JAMA Network Open* 2025;8:e258330. **Bibliographically verified.** The survey sample is observational and partly self-reported; the article retains the distinction between five approvals and 18 reported off-label benefits.
3. Boby M et al. [Open science discovery of potent noncovalent SARS-CoV-2 main protease inhibitors](https://doi.org/10.1126/science.abo7201). *Science* 2023;382:eabo7201. **Bibliographically verified.** The paper reports a lead-like inhibitor, not an approved Moonshot drug.
4. Gallegos JE et al. [The Open Insulin Project: A Case Study for “Biohacked” Medicines?](https://doi.org/10.1016/j.tibtech.2018.07.009). *Trends in Biotechnology* 2018;36:1211–1218. **Bibliographically verified.** This is a case study/perspective; the project’s [own technical progress report](https://openinsulin.org/spring-2021-progress-report-for-open-insulin/) is self-published and supports the unfinished-processing statement.
5. Scott T et al. [Drugit: crowd-sourcing molecular design of non-peptidic VHL binders](https://doi.org/10.1038/s41467-025-58406-0). *Nature Communications* 2025;16:3548. **Bibliographically verified.** One weak, structurally supported early binder, not a therapeutic.
6. Andreasson JOL et al. [Crowdsourced RNA design discovers diverse, reversible, efficient, self-contained molecular switches](https://doi.org/10.1073/pnas.2112979119). *PNAS* 2022;119:e2112979119. **Bibliographically verified, with a [2023 correction](https://doi.org/10.1073/pnas.2221251120).** The correction qualifies an architecture description, fixes a figure reference and supplementary figure, and adds a missing player credit; it is not a retraction.
7. Arias K, Taylor R. [Scientific Discovery at the Press of a Button: Navigating Emerging Cloud Laboratory Technology](https://doi.org/10.1002/admt.202400084). *Advanced Materials Technologies* 2024;9:2400084. **Bibliographically verified.** A first-hand feasibility account, not a comparative productivity or cost study.
8. OECD. [Guidance Document on Good In Vitro Method Practices (GIVIMP), Second Edition](https://doi.org/10.1787/5ba6777b-en). OECD Series on Testing and Assessment No. 421, 2025. **Bibliographically verified; the 169-page official PDF was inspected.** Its regulatory safety-assessment scope is broader than this article’s proposed discovery labels; it does not endorse those labels.

Seven journal/standards references passed the structured existence, metadata, and retraction checks; the Eterna correction is retained and linked. Some DOI resolver URLs returned 403 to automated URL checks, so DOI 403s are not represented as successful liveness checks. The Open Insulin progress report is attributed as a self-published project source. No cited journal article was found retracted. Verification of a citation is not independent replication of its scientific result.
