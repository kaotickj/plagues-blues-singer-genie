# Music Studio development instructions

Read handoff.md before continuing development.

Preserve existing functionality and regression tests.
Keep local settings, generated audio, credentials, model
weights and restricted research evidence out of this
public application repository. Share rights-cleared research through the canonical academic repository.

Test source changes using isolated profiles.
Do not claim that successful decoding establishes
acceptable musical or perceptual quality.

Development commits are not release authorization.
Do not publish releases without owner approval.

## Research scope and onboarding (2026-11-29)

Verified application repository ID 1427842480; academic namespace `music-studio`; active development branch at reconciliation `feature/minimax-local-audio-20261122`. Verify identity, branch, current revision and scope before changes. Read the sole local master `$HOME/AgentShared/AGENTS.md`, application instructions and handoff, and canonical public academic [AGENTS.md](https://github.com/kaotickj/applied-computational-audio-research/blob/main/AGENTS.md) and [RESEARCH_WORKFLOW.md](https://github.com/kaotickj/applied-computational-audio-research/blob/main/RESEARCH_WORKFLOW.md). Music Studio is one of three scientific workstreams with Voice Studio and Broadcast Station Handy; Local Chat is supporting infrastructure. Music synthesis, generation, perceptual quality, coherence, prompt/lyric adherence and local runtime integration are in scope. Owner listening has rejected generated audio; perceptual acceptance, not successful decoding or speed, is the primary release criterion. Handy remains the immediate priority. Preserve existing GPU policy and release gates.

## Mandatory runtime reporting

Every authorized experiment must register before launch and finalize through the qualified shared local finalizer regardless of success, failure, interruption, blocked, negative or inconclusive outcome. Use `research-experiment` where installed or `experiment_finalize.py run` with `$HOME/AgentShared/research/experiment-journals`; see the [technical interface](https://github.com/kaotickj/applied-computational-audio-research/blob/main/tools/research-sync/EXPERIMENT_FINALIZE.md). Use a fresh evidence directory, unique job, verified source revision, explicit rights-cleared evidence and eligible reproduction scripts. Keep restricted originals local. Record prompts, seeds where available, model/decoder/runtime settings, commands, hashes, listening observations, diagnostics, results, limitations and AI assistance. Routine rights-cleared academic reports and scripts require no separate approval. The coordinator stores scripts without executing them. Runtime finalization invokes Research Sync and returns the exact verified academic receipt or durable pending status. Scheduled recovery handles abandoned registered runs without repeating inference. Remote workers without local intake preserve runtime evidence and use the approved immutable distributed route. Migrate legacy self-reporting runners before reuse to avoid duplicates. Historical evidence, normal application use, third-party code and routine non-research unit tests are not retrofitted. Verify adoption before execution; installation is not universal enforcement.

Maintain application handoff and private research dossier after each meaningful increment; account for application and academic commits or explicit pending/not-applicable reasons and publication disposition. Never rerun inference to repair reporting. Authorized agents open PRs only when ready to merge and merge their own ready PRs with expected-head checks and verified integration. Preserve active branch and release boundaries, no force pushes, no direct writes to coordinator-owned records or merges of immutable research-submit branches. No GPU-policy or production change is authorized.

## Owner-directed objective: generate songs while aligning lyrics (2026-11-29)

Generate songs with synchronized word-level lyrics as part of the music generation workflow. Investigate native or incremental generation-time timing from each supported engine; where unavailable, automatically align the completed audio to supplied lyric text as an explicitly labeled fallback. Do not claim native timing support or acoustic accuracy without verification. Preserve authoritative intended lyrics separately from performed text and record omitted, repeated, extra and unresolved word occurrences. Preserve onset/offset, word identity, uncertainty, audio/reference hashes, model/backend version and timing provenance before grouping into display cues. Investigate reusable word-level interfaces with Voice Studio and Broadcast Station Handy without assuming the existing alignment backend is independently validated or suitable for all singing styles.

Treat singing recognition (audio-only) and known-text singing alignment as distinct research objectives. Investigate sustained vowels, melisma, varied pitch, vocal phrasing, long gaps and repeated lyrics. Do not arbitrarily shorten valid sustained words or equate note changes with word boundaries. Use independent timing references for absolute accuracy; candidate-generated timestamps and known-shift consistency are not ground truth. Maintain reference isolation and separate training/development/held-out evaluation. Automated timing is the goal; no manual annotation of the owner's song collection is required. Existing research acceptance criteria, GPU policies, priority, perceptual quality release blocker and release authorization remain unchanged.

See [Music Studio issue #1](https://github.com/kaotickj/plagues-blues-singer-genie/issues/1), [joint academic proposal #46](https://github.com/kaotickj/applied-computational-audio-research/issues/46) and the [integrated research protocol and literature review](https://github.com/kaotickj/applied-computational-audio-research/blob/7991d671aa64cf892afd1edd4561773db56d1916/music-studio/experiments/JOINT-SINGING-ALIGNMENT-PROPOSAL-20261129/revisions/0001/proposal.md). This objective is recorded for planning; it does not register or authorize execution of a specific experiment.
