# Git & GitHub Development Workflow

## 1. Purpose of this document

This document defines how our final-year project team will use Git and GitHub throughout development.

The repository is not only our code storage location. It is also our project-management, task-tracking, review, and collaboration platform.

Our goal is to create a professional but simple development workflow that helps a 4-member student team:

- prevent members from overwriting each other's work
- keep the `main` branch stable and releasable
- allow multiple people to work simultaneously
- track tasks, issues, and bugs clearly
- review code before merging
- maintain a clean change history
- identify who implemented what
- revert problematic changes safely
- manage experiments without polluting the stable codebase
- keep project work traceable from task to code to review to release

This workflow is designed to be practical for students who are still learning Git and GitHub, while still following modern team-development practices used in professional projects.

---

## 2. Repository structure and GitHub role

Our repository will serve these purposes:

- source code repository
- collaboration hub for the team
- issue tracker
- project management board
- branch-based development system
- pull request review workflow
- release and version tracking

### Main repository concepts

#### Repository
The GitHub repository is the central project home for all code, documentation, and project artifacts.

#### `main` branch
This is the stable branch. It should always be in a usable, working state.

#### Feature branches
These are used for new work such as implementing a feature, adding a module, or completing a major development task.

#### Bug-fix branches
These are used when fixing issues in existing code.

#### Experiment / research branches
These are used to test ideas or compare model settings, data approaches, or algorithm variants without affecting the stable project.

#### Documentation branches
These are used for writing or updating documentation, plans, or developer guides.

#### Pull Requests (PRs)
A pull request is a request to merge code from one branch into another, usually into `main`. It enables review and discussion before merging.

#### Issues
Issues represent work items such as tasks, bugs, enhancements, or research activities.

#### GitHub Projects
GitHub Projects are used to manage work visually on a Kanban-style board.

#### Milestones
Milestones represent major project goals or version checkpoints. They group related Issues together.

#### Releases / tags
Releases and tags mark stable project states such as `v0.5`, `v1.0`, etc.

---

## 3. Main branch policy

The `main` branch is the stable production branch for the project.

### Rules

- No direct pushes to `main`
- Every meaningful change must go through a Pull Request
- At least one other team member should review a PR before it is merged
- Code should be tested before requesting review
- `main` should remain in a working, stable state
- Unfinished experimental work must not be merged into `main` without explicit decision
- Small documentation or maintenance updates may still go through PRs, not direct pushes

### Why this matters

This keeps the project stable and prevents different members from overwriting each other’s work.

### Branch protection recommendations

On GitHub, configure branch protection rules for `main`:

1. Go to the repository
2. Open `Settings`
3. Open `Branches`
4. Add a branch protection rule for `main`
5. Enable:
   - Require pull request reviews before merging
   - Require status checks to pass before merging (if CI/test checks are added)
   - Require branches to be up to date before merging
   - Restrict direct pushes to `main`
   - Optionally require conversation resolution before merge

This is important for a professional workflow and makes the repository behave like a real team project.

---

## 4. Branching strategy

We are using a simple branch model that is suitable for a 4-person student team.

The workflow is intentionally not complex. We avoid over-engineering the branching setup.

### Recommended branch types

#### 1. Feature branch
Use for implementing new project features.

Example names:

- `feature/person-detection`
- `feature/osnet-reid`
- `feature/tracklet-generation`
- `feature/postgresql-storage`

#### 2. Bug fix branch
Use for fixing a known bug or issue in the current code.

Example names:

- `fix/tracklet-fragmentation`
- `fix/reid-embedding-error`
- `fix/database-connection`

#### 3. Research / experiment branch
Use for trying new ideas or comparing algorithm choices that are not yet part of the stable implementation.

Example names:

- `experiment/osnet-vs-resnet`
- `experiment/reid-threshold-tuning`
- `experiment/embedding-aggregation`

These experiments should be documented and should not automatically merge into `main`.

#### 4. Documentation branch
Use for documentation changes such as plans, project notes, or workflow updates.

Example names:

- `docs/v1-dataset-protocol`
- `docs/git-workflow`
- `docs/reid-evaluation`

#### 5. Refactoring branch
Use when improving code structure without changing functionality.

Example names:

- `refactor/reid-pipeline-structure`
- `refactor/storage-layer`

### Naming convention

Use lowercase and hyphen-separated names.

Good examples:

- `feature/person-detection`
- `fix/tracklet-fragmentation`
- `experiment/osnet-vs-resnet`
- `docs/git-workflow`

Avoid names like:

- `final`
- `update`
- `changes`
- `newbranch`
- `testrun1`

### What counts as a meaningful change?

A branch should be created for anything that is more than a tiny edit.

Examples of meaningful changes:

- a new module or feature
- bug fix in existing logic
- data pipeline changes
- new evaluation or testing work
- documentation update that matters to the team

Tiny typo fixes can still be done in a small documentation branch or with the team’s judgment, but we should not create a branch for every trivial edit.

---

## 5. Every member works on their own branch

Every team member must work on their own branch instead of writing directly to `main`.

This is one of the most important rules in the project workflow.

### Example team assignment

- Bhagya Dev G → `feature/person-detection`
- Fayas Asis → `feature/reid-embedding`
- Jeswin George → `feature/tracking`
- Sreenitha S → `feature/database`

All four members can work in parallel on different parts of the system without conflicting with each other.

### Basic lifecycle

```mermaid
flowchart LR
    A[main] --> B[Create feature branch]
    B --> C[Work locally]
    C --> D[Commit changes]
    D --> E[Push branch]
    E --> F[Open Pull Request]
    F --> G[Review]
    G --> H{Approved?}
    H -- Yes --> I[Merge into main]
    H -- No --> J[Fix requested changes]
    J --> D
    I --> K[Delete branch]
```

### Important rule

Members must not all work directly on `main`.

If a task is being started, the developer should first create a branch from `main`.

---

## 6. GitHub Issues

GitHub Issues are used to track tasks, bugs, enhancements, and research work.

### What is a GitHub Issue?

A GitHub Issue is simply a task or problem that needs attention.

It is a structured way to say:

- what needs to be done
- why it matters
- what the expected result is
- who is assigned to it
- whether it belongs to a milestone
- when it is done

### Simple analogy

- `Issue` = the task to do
- `Branch` = where the work happens
- `Pull Request` = the proposed solution for review

This distinction is very important for beginners.

### Examples of project issues

- Implement person detection module
- Integrate ByteTrack tracker
- Create PostgreSQL schema for observations
- Evaluate OSNet on MSMT17
- Fix tracklet fragmentation
- Prepare campus dataset annotation protocol
- Add evaluation metrics report

These are not code or branches; they are the work items that the team tracks.

---

## 7. How to create an issue

Follow these steps:

1. Open the GitHub repository
2. Click the `Issues` tab
3. Click `New issue`
4. Enter a clear title
5. Add the issue description
6. Assign the responsible team member
7. Add labels
8. Add a milestone if relevant
9. Add it to the GitHub Project board
10. Click `Submit new issue`

### Recommended issue structure

#### Title
Use a short, action-oriented title.

Examples:

- Implement OSNet ReID embedding extraction
- Add campus dataset annotation protocol
- Fix tracklet fragmentation under occlusion

#### Description
A good issue description includes:

- objective
- what needs to be done
- any relevant technical notes
- expected result
- acceptance criteria

### Example issue template

```md
## Objective
Implement the Re-ID embedding extraction pipeline using the OSNet baseline.

## Tasks
- load the pretrained Re-ID model
- preprocess observation crops
- extract and normalize embeddings
- save embeddings to the configured vector store
- validate output shape and consistency

## Acceptance criteria
- embeddings are generated for all processed observations
- embeddings are stored and linked to observation records
- output can be queried for cross-camera matching
```

Keep issue templates simple. Do not make them too heavy for a student project.

---

## 8. Issue → Branch connection

Each issue should usually map to a branch.

Example:

Issue:

- `#24 Implement OSNet ReID feature extraction`

Developer creates:

- `feature/osnet-reid`

Then the developer works in that branch and eventually opens a PR.

### Linking issues to pull requests

When creating the PR, include a reference to the issue:

- `Closes #24`

or

- `Fixes #24`

or

- `Related to #24`

This helps GitHub close the issue automatically when the PR is merged.

### Commit message example

```bash
git commit -m "feat: add OSNet embedding extractor (#24)"
```

This makes it easy to trace code commits back to the issue.

---

## 9. GitHub Projects

GitHub Projects are the team’s project management board.

This is the easiest way to visualize progress for a 4-member student team.

### Recommended project board columns

- Backlog
- Todo
- In Progress
- In Review
- Testing
- Done

### Purpose of each column

#### Backlog
New ideas, future work, research tasks, or not-yet-prioritized tasks.

#### Todo
Ready to be worked on.

#### In Progress
Someone is actively doing that task.

#### In Review
A PR is open and the work is being checked by the team.

#### Testing
The code or experiment is under validation.

#### Done
The task is complete and merged or verified.

### How to use the board

Every issue should live in a Project board.

When a task begins:

- move the issue from `Backlog` to `Todo`
- then to `In Progress`

When the developer opens a PR:

- move the issue to `In Review`

When the merge is complete and validation is done:

- move it to `Done`

This way the board is the visual source of truth, while the Issues hold the detailed task information.

### Important note

Do not duplicate work by creating separate project tasks and issue tasks for the exact same thing.

Use Issues as the task records and GitHub Projects as the visual board.

---

## 10. Assigning work

Issues should be assigned to the appropriate team member.

This helps everyone know what they are responsible for.

### Example team assignments

- Issue `Implement person detection` → Bhagya Dev G
- Issue `Integrate ByteTrack` → Jeswin George
- Issue `Build OSNet embedding extraction` → Fayas Asis
- Issue `Create PostgreSQL schema` → Sreenitha S

### Important principle

Assignment of an issue does not mean that the member owns the whole project area forever.

The team still collaborates and reviews each other’s work.

---

## 11. Commits

A Git commit records a logical set of changes.

Good commits are small, clear, and relevant.

### Commit naming conventions

Use conventional commit prefixes such as:

- `feat:` for new features
- `fix:` for bug fixes
- `refactor:` for restructuring code
- `docs:` for documentation updates
- `test:` for tests
- `chore:` for maintenance work
- `experiment:` for experimental work

### Examples

```bash
git commit -m "feat: add person detection module"
git commit -m "feat: integrate ByteTrack tracker"
git commit -m "fix: handle empty tracklet list"
git commit -m "refactor: separate ReID inference interface"
git commit -m "test: add cross-camera matching tests"
git commit -m "docs: update git workflow guide"
```

### Good commit practices

- commit related work together
- keep commits small and understandable
- do not commit a huge unrelated set of changes at once
- do not commit secrets or local configs
- do not commit large raw datasets or model checkpoints
- write clear and descriptive commit messages

### Avoid vague commit messages

Avoid messages such as:

- `update`
- `changes`
- `working`
- `final`
- `done`

These messages are not useful to the team later.

---

## 12. Pull requests

A Pull Request (PR) is the request to merge a branch into another branch, usually into `main`.

### Simple explanation

> “I finished my work on my branch and I want the team to review it before merging it into the stable project.”

### PR workflow

1. Finish the work on a feature/fix branch
2. Run relevant tests or sanity checks
3. Push the branch to GitHub
4. Open a Pull Request
5. Choose `main` as the target branch
6. Add a clear title and description
7. Link the related Issue
8. Request a reviewer
9. Wait for review comments
10. Fix any issues requested by the reviewer
11. Approve and merge
12. Delete the feature branch when appropriate

### Difference between a Pull Request and a git pull

A pull request is a GitHub workflow action where code is reviewed before merging.

A `git pull` is a Git command that updates your local branch with remote changes.

The two are different concepts and should not be confused.

---

## 13. Pull request template

Every PR should follow a practical standard. This keeps the code review process consistent.

### Recommended PR template

```md
## What changed?
Describe the changes made in this PR.

## Why?
Explain the reason for the change.

## Related issue
Closes #XX

## Testing performed
- [ ] Unit tests run
- [ ] Integration check performed
- [ ] Manual validation completed
- [ ] Documentation updated if needed

## Checklist
- [ ] Code tested
- [ ] No unrelated files changed
- [ ] No secrets or credentials committed
- [ ] Documentation updated if needed
- [ ] Ready for review
```

This is a practical template for a student project and not too complicated.

---

## 14. Code review process

Every meaningful PR should be reviewed by at least one other team member before merging.

### What reviewers should check

- correctness of the code
- readability and naming clarity
- consistency with the project structure
- error handling
- testing coverage and sanity checks
- accidental unrelated changes
- documentation updates if needed
- accidental secret leakage
- compatibility with the rest of the project

### Review behavior

A review is not a personal criticism. It is a quality check for the project.

The reviewer may:

- approve the PR
- request changes
- leave comments
- reject the PR if necessary

### What the developer should do after comments

- read the review carefully
- fix the requested issues
- push more commits to the same branch
- request re-review when ready

### Recommended team rule

For this project, use a simple review rule:

> At least one other team member reviews meaningful PRs before merging into `main`.

---

## 15. Merge policy

The team has no hierarchy, so we should keep merge responsibility simple and transparent.

Recommended policy:

- a developer opens the PR
- another team member reviews it
- reviewer approves it
- the developer or approver merges it
- branch is cleaned up after merge

### Merge strategy recommendation

For this project, use `Squash and merge` as the default strategy.

Why this is a good fit:

- keeps `main` history cleaner
- reduces noisy commit history
- easier to understand what was merged
- simpler for student team members learning GitHub

Use it consistently unless there is a special reason to do otherwise.

---

## 16. Keeping branches updated

When a team member has been working on a branch for some time, `main` may have changed.

That is normal in a group project.

Before merging, update the feature branch with the latest `main` changes.

### Example workflow

```bash
git switch main
git pull

git switch feature/my-task
git merge main
```

This ensures the branch is based on the latest stable code.

### Why this is important

It reduces merge conflicts and keeps work aligned with the current project state.

---

## 17. Merge conflicts

A merge conflict happens when Git cannot automatically decide which version of the file should be kept.

This usually happens when two people edit the same file in different ways.

### How to handle conflicts

1. Check the conflict markers in the affected file
2. Identify which code should remain
3. Keep the correct project logic
4. Remove the conflict markers
5. Save the resolved file
6. Stage the resolution
7. Commit the resolution
8. Continue the merge or finalization workflow

### Safe guidance

Do not blindly choose `ours` or `theirs` without understanding the code.

If there is uncertainty:

- ask the team member who changed the file
- review the code before deciding
- test the result after resolving the conflict

### Example

```bash
git status
git add resolved-file.py
git commit -m "fix: resolve merge conflict in tracking module"
```

---

## 18. GitHub Milestones

Milestones help the team organize the project into major phases.

For our project, milestones can represent important development stages such as:

### V1 — Multi-Camera Person Re-ID Baseline
- detection pipeline
- tracking pipeline
- Re-ID embeddings
- cross-camera matching
- evaluation

### V2 — Topology-Aware Re-ID
- topology modeling
- transition-aware association
- candidate filtering constraints

### V3 — Quality-Aware Fusion
- quality estimation
- quality-aware weighting
- context-aware identity decisions

### Final — Research Evaluation and Release
- final report
- validation
- documentation
- release

### Relationship between milestones and issues

- Issues represent the work items
- Milestones group related work into a larger phase

This is a useful way to track delivery over time.

---

## 19. Releases and tags

Releases are used to mark meaningful project versions.

This project should use Git tags/releases for stable milestones.

### Example release strategy

- `v0.1` — repository setup and baseline structure
- `v0.5` — initial prototype pipeline
- `v1.0` — complete V1 multi-camera Re-ID baseline
- `v2.0` — topology-aware Re-ID system

### Why releases matter

- mark stable project states
- provide a clean checkpoint for evaluation
- help with documentation and presentation
- make it easy to compare versions

Releases should represent meaningful milestones, not every small development change.

---

## 20. Experiment branches

Because this is an AI and ML research project, some work will involve experiments.

We should use experiment branches for non-stable trial work.

Example branch names:

- `experiment/osnet-vs-resnet`
- `experiment/reid-threshold-tuning`
- `experiment/embedding-aggregation`

### Why experiments are separate

An experiment may produce interesting results, but it should not automatically become part of the stable project until it is validated.

### Recommended rule

- experiments stay on their own branch
- results are documented
- if the experiment is successful and useful, it can become a feature branch or be merged via a PR
- if it is unsuccessful, it can be discarded cleanly

This prevents the `main` branch from becoming an unstable research sandbox.

---

## 21. Dataset and large file policy

This project involves CCTV videos, image crops, embeddings, model artifacts, and possible evaluation outputs. These should not all be committed to GitHub normally.

### Files that should not be committed to the main repository

- raw CCTV recordings
- large datasets
- large image collections
- model checkpoints
- embedding exports
- generated outputs
- temporary experiment artifacts
- local environment files
- secrets and access credentials

### Recommended practice

Keep the repository focused on:

- source code
- scripts
- configs
- docs
- metadata templates
- small validation examples

Use a separate storage location for very large or private data.

### `.gitignore`

Use `.gitignore` to avoid committing large generated data and local files.

### Git LFS

Git LFS may be considered if the project later needs to store large model files or image datasets. It should only be introduced if genuinely necessary. It should not be forced on the project without a real need.

---

## 22. Secrets and credentials

Never commit secrets to the repository.

This includes:

- API keys
- passwords
- access tokens
- database credentials
- cloud credentials
- private environment files

### Good practice

Use a `.env.example` file with placeholder values, for example:

```env
DATABASE_URL=
API_KEY=
```

Then keep the actual `.env` file in local development only and ensure it is ignored by Git.

This is important for security and project cleanliness.

---

## 23. Daily development workflow

This is the standard workflow every team member should follow when starting a task.

### Starting work

```bash
git switch main
git pull

git switch -c feature/my-task
```

### During work

```bash
git status
git add .
git commit -m "feat: implement my task"
```

### Push the branch

```bash
git push -u origin feature/my-task
```

### Open PR

- Go to GitHub
- Open the repository
- Click `Compare & pull request`
- Set `main` as the target branch
- Add description and issue link
- Request a reviewer

### After merge

```bash
git switch main
git pull
git branch -d feature/my-task
```

This is the basic day-to-day working pattern for the project.

---

## 24. What not to do

The following should be avoided at all costs:

- pushing directly to `main`
- force-pushing shared branches without understanding the consequences
- committing secrets or credentials
- committing large raw datasets or model checkpoints
- mixing unrelated features into one pull request
- merging a PR without review
- deleting someone else’s active branch without agreement
- making giant unrelated commits
- using vague commit messages like `update` or `final`
- resolving merge conflicts without understanding the code
- creating unnecessary branches for every tiny change

---

## 25. Example complete workflow from start to finish

### Example task

Implement OSNet Re-ID embedding extraction.

### Step 1: create issue
Create an issue titled:

- Implement OSNet ReID embedding extraction

Assign it to a team member and add labels such as `v1`, `model`, `backend`.

### Step 2: create branch
The assigned developer creates:

```bash
git switch main
git pull
git switch -c feature/osnet-reid
```

### Step 3: work and commit
The developer implements the embedding extraction logic and commits:

```bash
git add .
git commit -m "feat: add OSNet embedding extractor"
```

### Step 4: push branch
```bash
git push -u origin feature/osnet-reid
```

### Step 5: open PR
Open a PR into `main` with:

- title: `feat: add OSNet embedding extractor`
- description describing the change
- `Closes #24` in the PR description

### Step 6: review
Another team member reviews the PR.

### Step 7: changes requested
The reviewer asks for a fix. The developer updates the code and pushes a new commit.

### Step 8: approval and merge
Once the reviewer approves, the PR is merged into `main`.

### Step 9: issue closes
If configured correctly, the linked issue is automatically closed.

### Step 10: clean up
Delete the feature branch after merge.

This is the complete team development lifecycle.

---

## 26. Team quick reference

Use this as the short cheat sheet for the whole team.

```text
Need to implement something?
→ Create or pick an Issue
→ Create a feature/fix branch
→ Work and commit in small logical steps
→ Push the branch
→ Open a Pull Request
→ Get review
→ Fix requested changes
→ Merge into main
→ Delete the branch

Found a bug?
→ Create a bug-fix Issue
→ Create a fix branch
→ Fix and validate
→ PR and review
→ Merge

Want to test an idea?
→ Use an experiment branch
→ Document the result
→ Do not merge automatically into main

Need to update documentation?
→ Use a docs branch
→ Open a PR
→ Review and merge
```

---

## 27. Project-specific consistency

This workflow is designed for our actual project with the following real project areas:

- Person Detection
- ByteTrack tracking
- Tracklet generation
- OSNet / Re-ID embedding extraction
- Cross-camera matching
- PostgreSQL / pgvector storage
- dataset preparation
- evaluation pipelines
- V1 baseline implementation
- future V2 topology layer
- future V3 quality-aware fusion and dynamic graph work

These are only examples for illustrating the GitHub workflow. The core workflow stays the same regardless of the technical area.

---

## 28. Final team rule

The most important team rule is simple:

> Work on a branch, review in a pull request, and merge only into a stable `main` branch.

This keeps the project professional, organized, and safe for all four team members.

No one should directly push experimental or unreviewed work to `main`.

If anyone is unsure what to do, the correct process is always:

1. create or claim an Issue
2. create the appropriate branch
3. implement the work
4. commit with a clear message
5. push the branch
6. create a PR
7. request review
8. merge only after review and validation

---

## 29. Recommended final document location

This document should be kept in the project documentation folder as:

`docs/guides/GIT_GITHUB_WORKFLOW.md`

This gives the team a single shared document that explains exactly how to use Git and GitHub during the project lifecycle.

It is a practical operating guide for the team and should be used whenever a member is unsure about the correct workflow.
