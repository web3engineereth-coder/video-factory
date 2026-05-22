# Repository Audit

## One Sentence Summary

This repository currently mixes four different concerns into one workspace: a short-video production pipeline, a TTS lab, a YOLO analysis lab, and a vendored third-party GPT-SoVITS runtime.

That is the main reason the structure feels noisy and the valuable pieces are hard to find.

## Current Capability Map

### 1. Root pipeline: short-video production

Primary source directories:

- `scripts/`
- `content/`
- `assets/templates/`
- `assets/fonts/`
- `assets/images/`

Two workflows currently coexist at the root:

- `scripts/run.py`
  - inbox-driven automation
  - reads from `inbox/`
  - writes one folder per episode into `videos/`
  - calls many other scripts through subprocess
- `scripts/pipeline.py`
  - config-driven manual workflow
  - reads from `content/episodes/*.json`
  - writes intermediate files into `work/` and final files into `output/`

This means the root project already has two different orchestration styles, two output conventions, and two mental models for "what one episode is."

### 2. `voice-lab/`: TTS and voice cloning workflow

Primary source directories:

- `voice-lab/scripts/`
- `voice-lab/config/`
- `voice-lab/config.yaml`

Core capability:

- prepare or validate voice dataset
- run GPT-SoVITS API-based TTS
- optionally support fine-tuning workflow

Important detail:

- `voice-lab` is a standalone subproject with its own `pyproject.toml`
- it depends on `../GPT-SoVITS/`
- it is not really part of the root runtime, but the current repo layout makes it feel tightly coupled

### 3. `delta-yolo-analysis/`: game video analysis and publishing

Primary source directories:

- `delta-yolo-analysis/scripts/`
- `delta-yolo-analysis/README.md`

Core capability:

- YOLO inference on gameplay footage
- optional dataset preparation and training
- auto-edit vertical publishable videos
- optional handoff from `voice-lab/output/voice.wav`

Important detail:

- README says this subproject should not touch root main flow
- but it still lives inside the same repository and carries its own outputs, datasets, runs, models, and input videos

### 4. `GPT-SoVITS/`: vendored third-party runtime

This is not your business logic.

It is a large dependency tree checked into the workspace and currently dominates repository size. Its presence makes the project look much larger and much messier than your own system actually is.

## Size and Noise Snapshot

Approximate directory sizes observed:

- `scripts/`: 392 KB
- `content/`: 32 KB
- `assets/`: 113 MB
- `voice-lab/`: 131 MB
- `videos/`: 266 MB
- `delta-yolo-analysis/`: 2.4 GB
- `GPT-SoVITS/`: 7.9 GB

Interpretation:

- the code that expresses your product logic is small
- the bulk of the repository is generated output, training assets, datasets, models, or third-party runtime

This is good news, because it means the chaos is mostly a boundary problem, not a code-volume problem.

## Where The Real Value Lives

If we do subtraction, these are the pieces worth protecting first:

- root `scripts/`: the short-video assembly know-how
- `content/episodes/` and `content/scripts/`: reusable content structure
- `assets/templates/`: packaging creative decisions into templates
- `voice-lab/scripts/` and `voice-lab/config.yaml`: your TTS operational knowledge
- `delta-yolo-analysis/scripts/`: your YOLO-to-video editing workflow

These are the project's real assets.

The following are valuable as runtime material, but not as repository structure:

- `videos/`
- `runs/`
- `delta-yolo-analysis/output/`
- `delta-yolo-analysis/datasets*`
- `voice-lab/output/`
- `GPT-SoVITS/`

## Structural Problems

### 1. No single product boundary

The repository currently behaves like:

- product code
- media warehouse
- experiment lab
- model storage
- generated output archive
- third-party vendor directory

all at once.

That makes every command, every git status, and every onboarding step harder than it should be.

### 2. Root project has two competing workflows

At the root you have both:

- `inbox -> videos/` automation
- `content config -> output/work/` production flow

Both are useful, but together they create ambiguity:

- which one is canonical?
- which files are source of truth?
- where should a future backend API call write its job state?

### 3. Subprocess orchestration instead of shared application code

Most flows shell out into sibling scripts instead of importing stable modules.

This causes:

- duplicated path logic
- weak type boundaries
- hard-to-test stages
- fragile error handling
- poor reuse when you later build a web backend

### 4. Output paths are inconsistent

Current output patterns include:

- `videos/<date>_<slug>/`
- `output/...`
- `work/...`
- `voice-lab/output/...`
- `delta-yolo-analysis/output/...`
- `runs/...`

This is a big source of the feeling that "valuable things are lost among garbage."

### 5. Dependency ownership is unclear

The root `pyproject.toml` is very small, but actual functionality depends on much more than it declares. That makes the repo look simpler than it is, while runtime behavior is actually more complex.

### 6. Generated artifacts pollute version control

Before ignore cleanup, `git status` is dominated by:

- generated media
- training runs
- vendored third-party files
- local IDE and environment files

That makes it hard to see meaningful source changes.

## Target Direction

The clean target is not "one giant smarter script."

The clean target is:

1. one backend-oriented application core
2. multiple optional pipelines attached to it
3. all generated assets outside source control
4. clear separation between source, runtime data, and experiments

## Recommended Target Layout

This is the structure I would move toward:

```text
app/
  domain/
  services/
  pipelines/
    publish/
    tts/
    yolo/
  adapters/
    ffmpeg/
    whisper/
    gpt_sovits/
  api/
    http/

config/
  templates/
  presets/

content/
  episodes/
  scripts/

assets/
  fonts/
  images/
  templates/

tools/
  one-off maintenance scripts

runtime/
  inbox/
  jobs/
  exports/
  review/

labs/
  voice-lab/
  delta-yolo-analysis/

vendor/
  GPT-SoVITS/
```

Notes:

- `app/` becomes the future backend core
- `runtime/` holds non-source generated files
- `labs/` holds experimental or semi-independent projects
- `vendor/` makes third-party code explicit

## What To Keep Together vs Split

### Keep inside the main product

- short-video publish pipeline
- subtitle generation and burn-in
- cover generation
- review/export packaging
- template selection

### Keep adjacent but isolate

- `voice-lab/`
- `delta-yolo-analysis/`

They should remain usable, but not define the root project shape.

### Remove from the repository center

- generated videos
- training runs
- downloaded datasets
- local BGM files
- vendored runtime noise

These should live in runtime paths, external disks, or separately managed stores.

## Stabilization Roadmap

### Phase 1: stop the bleeding

- ignore generated outputs and heavy local runtimes
- document the real module boundaries
- decide one canonical root pipeline

This patch already handles the first two items.

### Phase 2: define the canonical product flow

Choose one root workflow as canonical:

- either `scripts/run.py` becomes the official ingest pipeline
- or `scripts/pipeline.py` becomes the official staged production pipeline

Recommendation:

- keep `pipeline.py` ideas as the canonical core because it already has stage boundaries and validation
- treat `run.py` as an ingest convenience layer that creates a job and then calls the canonical pipeline

### Phase 3: convert scripts into importable modules

Refactor from:

- `scripts/*.py` calling sibling scripts via subprocess

to:

- `app/pipelines/...`
- `app/services/...`
- thin CLI wrappers only at the edge

That is the key step that enables a web backend later.

### Phase 4: unify job state

Each production job should have one folder with predictable structure, for example:

```text
runtime/jobs/<job_id>/
  source/
  inputs/
  intermediate/
  outputs/
  review/
  job.json
```

This eliminates the current split across `videos/`, `output/`, and `work/`.

### Phase 5: add backend surface

Once the pipeline is module-based:

- expose job creation
- expose stage status
- expose artifact listing
- expose retry per stage

Then a web frontend becomes straightforward instead of bolted on.

## Immediate Practical Decisions

If the goal is "do subtraction first," the next best decisions are:

1. Declare the root product as "video publish backend," not "everything media-related."
2. Move `voice-lab` and `delta-yolo-analysis` conceptually into labs.
3. Stop treating generated media as repository content.
4. Pick one canonical job folder structure before any web work starts.

## Recommended Next Execution Step

Best next refactor with highest leverage:

- create an `app/` package
- extract shared path/config/job models from `scripts/run.py`, `scripts/pipeline.py`, and `scripts/common.py`
- keep current scripts as wrappers temporarily

That gives you a migration path without breaking today's production habits.
