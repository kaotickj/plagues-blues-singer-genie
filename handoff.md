# Development handoff

## MS-PUBLIC-02 research checkpoint (2026-12-01)

### MS-BARK-10-ASR selective lexical checkpoint

Academic commit `0b0de9a2fd4abdcefe4b66433148dbe9b57cea58`: 18 new Vulkan0 recognitions, 27 frozen historical transcripts verified, six original WAVs unchanged. B errors independent/fine-only/coarse+fine/full-history 18/21/34/33 of 54 correlated word assessments; fine-only retains unanimous exact B-41006 and improves or ties full history in all nine comparisons, but remains three errors behind independent. Coarse-fine 41005 native seven full-scale excursions, PCM16 six limit samples; causal contribution unestablished. Next MS-BARK-10-ACOUSTIC: six CPU-only matched transitions using exact qualified functions, reuse verified independent/full-history measurements, no composite score or new inference. Owner requests optional informal playback of subsequent generation outputs; offer local playback without requiring listening tests or altering scientific scoring. No production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7323186022). Local private continuity and coordinator accounting pending verification.

### MS-BARK-10 selective acoustic ablation checkpoint

Academic commit `8f7f8ffc3735508589d5576f01f57a8511681e00`: six generated, all 12 semantic hash comparisons exact, fine-only coarse hashes exact 3/3, coarse+fine coarse hashes changed 3/3; all fine and waveform hashes changed, all sample counts preserved, zero nonfinite. Coarse-fine 41005 has seven native full-scale excursions (peak 1.07163). Next MS-BARK-10-ASR: 18 new guarded audio-only recognition runs, reuse 27 frozen historical transcripts, same PCM16 conversion with explicit conversion diagnostics, separate lexical and acoustic scoring. No new generation, owner listening or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7323015549). Local private continuity and coordinator accounting pending verification.

### MS-BARK-10-EQUIV exact live equivalence checkpoint

Academic commit `00329c528e48f90422878f906cbfab6ba8a144fd`: one guarded independent B-41004 generation through qualified router, all four native token hashes/shapes/dtypes and native WAV hash exactly equal historical control; all three stages history absent; stage methods and GenerationMixin restored, history tensors unchanged. Equivalence is scoped to tested seed/prompt/runtime. Next MS-BARK-10: six matched fine-only and coarse+fine generations across seeds 41004–41006, verify raw semantic/semantic hashes versus independent controls, coarse hash additionally for fine-only; preserve negative stage-isolation evidence without retries. Separate frozen ASR and acoustic scoring. No new model downloads, owner listening or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7322018188). Local private continuity and coordinator accounting pending verification.

### MS-BARK-10-PREP stage-routing checkpoint

Academic commit `199689aff91049fe67b8e2c0cfbab43086bea4d3`: 72/72 simulated stage calls, 4/4 negative controls, exact source hashes, direct top-level stage history forwarding with no additional loaded uses. Qualified helper SHA256 `7b7cba0aea4a5379ef2580d71892a313796ea2f6d996095f4275e8b86b2ee48e`. Next MS-BARK-10-EQUIV: one guarded FP32 independent B-41004 generation through the same helper with all history stages disabled; verify all four token hashes, native waveform, stage audit and restoration against frozen MS-BARK-07. Negative equivalence blocks ablation; positive equivalence limited to tested condition. Subsequent six matched selective generations, independent ASR/acoustic scoring, no owner listening or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7321810485). Local private continuity and coordinator accounting pending verification.

### MS-BARK-09 matched acoustic checkpoint

Academic commit `7bb0af5b2a5de9c993c62a8ede85b5e6cfb393b8`: six matched transitions, nine unchanged waveforms. Full history reduces spectral, chroma, absolute level and DC distances on all three seeds; sample jump and envelope-periodicity distance lower only 1/3 each. Only one complete matched pitch comparison, 383.6192→0.93524 cents. Existing B lexical errors 18→33/54. Acoustic descriptors are not perceptual quality, singer identity or beat phase evidence. Retain independent lexical control; next MS-BARK-10-PREP CPU-only exact installed interface and stage-routing qualification, no inference, then separately qualify live no-history equivalence before stage-selective ablation. No owner listening or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7321648767). Local private continuity and coordinator accounting pending verification.

### MS-BARK-09-PREP acoustic diagnostics checkpoint

Academic commit `20c8eece841e1b8ed17277fdbbd18bd0d2ec050f`: 19/19 synthetic qualification checks passed and all nine source recordings verified unchanged. All 18 head/tail windows support spectral, chroma and envelope-periodicity descriptors; 15/18 meet the periodic pitch coverage gate, only seed 41006 has complete matched pitch-distance evidence. No inference or perceptual qualification. Next MS-BARK-09: compare six transitions using identical qualified functions, 3-second windows, signed deltas and explicit missingness, report metrics separately without composite quality scores. No new generation, owner listening, or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7321513295). Local private continuity and coordinator accounting pending verification.

### MS-BARK-08-ASR negative lexical checkpoint

Academic commit `9731c7aa36f1201d6015899401b81122398c9459`: nine conditioned recognition runs Vulkan0, 18 historical transcripts verified and error counts reproduced, no new generations. Independent→conditioned B pooled errors 18→33/54; 0/9 improved, 3/9 tied, 6/9 regressed, insertions 1→6; no detected A-specific lexical carryover in either group. Whole-line errors with unchanged A 43→58/117, historical full-line 62/117. Retain independent segmentation as provisional lexical control; do not promote tested full-history conditioning. Next CPU-only registered qualification of musical-boundary diagnostics with deterministic positive/negative controls before matched continuity comparison; no singer-identity, perceptual quality or production claim. No new generation or owner listening. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7318738341). Local private continuity and coordinator accounting pending verification.

### MS-BARK-08 live conditioning checkpoint

Academic commit `ae4fb7b17765ab505281b55a664f95cd5ed9bf10`: three matched history-conditioned B generations completed, nine stage-entry checks exact, all four token stages captured, finite native waveforms and no full-scale excursions. Independent→conditioned durations by seed 41004/41005/41006: 5.3467→14.9867, 7.9867→6.0000, 7.4933→5.7867 s. All terminal EOS below cap; all RMS amplitudes decreased. No claim of lyrical or musical improvement. Next MS-BARK-08-ASR: nine audio-only Vulkan0 recognition runs on frozen conditioned B waveforms, compare against existing independent B and unchanged A counts, report exact matches and exploratory phrase-A lexical carryover. No new generation, owner listening or production integration. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7318623097). Effective internal history consumption and conditioned instrumentation equivalence remain unqualified. Local private continuity and coordinator accounting pending verification.

### MS-BARK-08-PREP checkpoint

Academic commit `1a3c73fa74bfbcde2cc9ebddacde9b62bef9f999`: six captured histories structurally qualified, terminal EOS removed, offset-interleaved coarse conversion and fine-prefix equality exact, lossless NPZ and exact installed processor conversion. Maximum absolute rate residual 0.947896 codec frames. No weights loaded, no GPU or inference. Next MS-BARK-08: three history-conditioned B generations using matched A history, identical B prompt/seed/temperatures, all three seeds retained including failure seed 41004; verify actual stage history delivery, preserve native output and intermediate tokens. Effective consumption is governed by installed source/window rules, not whole supplied history by assumption. Independently score lexical and continuity evidence, no production adoption or owner listening. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7318198933). Local private continuity and coordinator accounting pending verification.

### MS-BARK-07-ASR checkpoint

Academic commit `71689c53ac569f836e05d682758db10dfe91d4ad`: 18/18 recognition runs report Vulkan0, six exact phrase recognitions, unanimous exact only B-41006. All three engines improve on seeds 41005/41006 and regress on 41004; pooled descriptive errors 62→43, deletions 32→17. Qwen alone recovers both phrases exactly for 41006; no independently established complete rendition or perceptual quality. Next MS-BARK-08-PREP: registered CPU-only verification of captured arrays, native history codebook mapping, exact round-trip and installed processor acceptance; no model weights/inference. Live history conditioning remains separate. No owner listening or production changes. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7318056706). Local private continuity and coordinator accounting pending verification.

### MS-BARK-07 phrase generation checkpoint

Academic commit `b80c4bfe7b67cf50050b82f93024976b24ada043`: six independent short-phrase generations completed, all four token stages captured per condition, all finite native 24 kHz audio and no full-scale excursions. All six terminal EOS before 768-token cap; phrase A duration 5.88–14.96 s, phrase B 5.3467–7.9867 s; combined mean 18.2133 s versus historical full-line 14.8178 s. Duration is not lyric completeness or perceptual quality. Next MS-BARK-07-ASR: 18 audio-only recognition runs on six frozen new waveforms, using existing qualified three-engine Vulkan0 route and frozen transcripts before scoring; compare summed phrase S/D/I and concatenated-hypothesis edit distance separately with same-engine, same-seed historical full-line 13-word reference. No regeneration, owner listening, history conditioning, or production change. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7317910249). Central/private continuity and coordinator application accounting pending verification.

### MS-BARK-06C instrumentation checkpoint

Academic commit `adce6b2a4660991ab4ac3bdca27d672431cc6506`: matched instrumented and uninstrumented seed-41004 native audio exactly equals historical baseline, zero sample difference, four token stages captured. Returned semantic sequence 749 tokens including EOS at 748, configured cap 768; coarse 2248 tokens, fine eight codebooks by 1124 frames, 14.9867 s native output. Explicit EOS below cap does not establish why generation terminated or prove physical lyric omissions. Adapter qualified for tested condition only. Next MS-BARK-07: independent short phrases with unchanged temperatures and matched seeds 41004–41006, historical full-line controls, condition-isolated private token files, then separately registered audio-only recognition and occurrence-level evaluation; history conditioning remains a separate future factor. No new owner listening, no production change. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7317205011). Central/private continuity and coordinator application accounting pending verification.

### MS-BARK-06B-AUDIT checkpoint

Academic commit `cfe4045e3cfabe5344c95575d27a8022efc83156`: 18/18 frozen transcripts and prior edit counts verified, 10/18 multiple optimal alignments, zero new inference. Certain intended-word matches default first/second phrase 48/63 and 9/54, candidate 24/63 and 0/54. No possible final-word match in either configuration. Two clips unanimously yield only the first seven words. These are intended-text recognition observations, not physical generator omissions. Next MS-BARK-06C: qualify process-local intermediate token capture against an uninstrumented matched-seed control, retain semantic raw output/EOS diagnostics and coarse/fine arrays privately; no installed package modification, no production adoption. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7316857997). Local private continuity and coordinator accounting remain pending verification.

### MS-BARK-06B recognition checkpoint

Academic commit `ae286f916e7befa96a331d7f4388a7ec52f6c467`: 18/18 frozen audio-only recognition runs report Vulkan0; zero new generations. Intended-text WER default/candidate: Qwen 46.15%/79.49%, Cohere 61.54%/79.49%, Canary 51.28%/79.49%; no exact matches. Two noise-labeled candidates yield 100% and 92.31% WER across all three engines. Two clips have unanimous seven-word matches, six deletions each. Next registered CPU-only audit of frozen transcripts, including optimal alignment occurrence ambiguity, without rerunning inference; then qualify known-text controls and intermediate Bark token capture. No production change, no generalized recognition accuracy or musical-quality claim. [Issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41#issuecomment-7306820271). Private continuity and coordinator accounting remain pending verification.

Owner-directed [academic issue #41](https://github.com/kaotickj/applied-computational-audio-research/issues/41). Standalone Bark Large (suno/bark revision 70a8a7d34168586dc5d028fa9666aceade177992) generated native 24 kHz mono audio on the qualified local ROCm path. No Bark production integration. Retain ACE-Step default and MiniMax experimental status.

Immutable academic integration commits: MS-BARK-01 r1 failed pre-inference `c5fefb8ae28dfba4e3269766a20a306c839f8324`, r2 executed `a991ce82bbfe9a307f3ebf4128a5aa4b71bdbb55`; MS-BARK-02 `093b888a8b4b881ccfb15c24269753db247be111`; MS-BARK-03 `310b4dd0044dcb93f60aaca9455d31bab721f855`; MS-BARK-04 `06e126fcca7ac9977ddc622e3a5fe359c26a4be0`; MS-BARK-05 `d76fac5455f38c5bfa638e1cf337d424eb31fd72`; MS-BARK-05-LISTEN r1 terminal failure `ae03b3a5a85347cbcb94881848f599bcd512149d`, r2 executed `0973eb2b7761fc5c6337b22256acf17a4d3b484b`; MS-BARK-06A `dcfbaf873eb11095f160168fda6cc34cbe5f927d`. Historical A sample identity remains ambiguous; preserve both.

Single-seed semantic temperature 0.40 preference failed replication: control 0.70 yielded 3/3 sung, candidate 0/3; neither accepted in any of three concealed-label pairs, 0/6 production-ready. Restore 0.70/0.70/0.50 research control. Acoustic diagnostics on the same six recordings showed strong harmonicity and pitch coverage in one noise-labeled output, and lower harmonicity and coverage in the other; do not treat these proxies as quality classifiers. No new generation for diagnostics. Owner requests automated evaluation rather than repeated personal listening. Next: MS-BARK-06B audio-only recognition with intended lyrics withheld until outputs frozen; qualify existing Handy engines and independent reviewers. Later, qualify history-token adapter: installed Bark API accepts history at three stages but top-level generate returns audio, not intermediate token histories. No bundled history presets found. No application source/runtime/GPU-policy or release change. No generalization from six exposed recordings.

Application handoff updated on active development branch only; local private handoff, central master, full dossier and coordinator application accounting must be reconciled independently. Preserve all original receipts, never rerun to repair reporting. AI assistance: ChatGPT.

## Runtime reporting reconciliation (2026-11-29)

Documentation-only onboarding checkpoint. Academic policy integration `a20f970c8fa078c56664c10b46cafe4a20667f72`. Music Studio is a distinct research workstream; the local finalizer and scheduled recovery are qualified. All new authorized experiments require runtime reporting. No application code, GPU policy, deployment, release or scientific execution changed. Local onboarding and individual runner adoption remain pending verification. Historical application state follows.


Music Studio 0.3.8 development source integration.

The development branch includes the existing songwriting
and model-management functionality, task-specific writing
contracts, activity reporting, MiniMax warm-worker controls,
and experimental instrumental metal stingers.

The regression suite includes offline MiniMax worker
lifecycle tests. Actual model inference, perceptual quality,
and installer behavior require separate validation.

ACE-Step remains the default full-song engine.
MiniMax remains experimental and requires an external
local runtime and model installation.

No release is authorized by this source integration.

## Generation-time lyric alignment objective (2026-11-29)

Owner-directed documentation-only checkpoint. Music Studio shall generate songs while aligning lyrics. See AGENTS.md and [application issue #1](https://github.com/kaotickj/plagues-blues-singer-genie/issues/1). Shared research scope covers singing-specific acoustic recognition, duration-aware forced alignment (especially sustained vowels and melisma), native/incremental generation timing and automatic final acoustic alignment as a fallback.

Canonical academic proposal: [issue #46](https://github.com/kaotickj/applied-computational-audio-research/issues/46), immutable submission commit `4a64e1c4c0410c25899067b9057954d881e69776`, [integrated protocol](https://github.com/kaotickj/applied-computational-audio-research/blob/7991d671aa64cf892afd1edd4561773db56d1916/music-studio/experiments/JOINT-SINGING-ALIGNMENT-PROPOSAL-20261129/revisions/0001/proposal.md) at `7991d671aa64cf892afd1edd4561773db56d1916`. Academic record and index observed on canonical main; exact local coordinator receipt and central local continuity reconciliation pending. Scientific status remains proposed; no experiment, inference, training, runtime or release change occurred. The application baseline for this documentation increment is `2ca4df8df9e406c5ed75d4328035e1ba44db1a55`.

Next checkpoint: register an approved assignment to inspect timing capabilities of the generation engines and define a common provenance-preserving word-level output contract. Preserve existing priority, perceptual quality gate, GPU policy and release boundaries. Use the qualified reporting workflow for any subsequent authorized experiment. AI assistance: ChatGPT protocol and documentation drafting.
