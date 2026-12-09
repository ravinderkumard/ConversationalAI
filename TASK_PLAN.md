# Assignment 1, Phase I: Task Plan

**Course:** AIMLCZG521, Conversational AI (10 marks, group of exactly four)
**Group:** 61
**Topic:** Wildlife rehabilitation and release-readiness coordinator. Track rescued-animal intake, observation records and rehabilitation milestones, and prevent release recommendations when mandatory readiness checks are incomplete.
**Suggested stack:** Python, FastAPI, SQLite
**Phase II extension (Appendix A):** species-guideline retrieval, milestone analytics, veterinary review workflow and release approval tools
**Brief:** [AIMLCZG521_CRB_Assignment_1_Phase_I.docx.pdf](AIMLCZG521_CRB_Assignment_1_Phase_I.docx.pdf)
**Target:** finish by Sat, 19 Dec 2026 (provisional: the PDF gives no deadline, so check Taxila and adjust the dates)
**Last updated:** 8 Dec 2026

**Status:** ✅ Done  🟡 In progress  ⬜ Not started

For build tasks, "Done" means the code has run and produced its output. Screenshots are tracked separately below, and the report in task 26.

## Progress

| Status | Tasks | Estimated hours |
|---|---|---|
| ✅ Done | None | 0 |
| 🟡 In progress | 1, 5, 6, 9–20, 24 and 25 | 40 |
| ⬜ Not started | 2–4, 7, 8, 21–23 and 26–30 | 23.5 |
| **Total** | **30** | **63.5** |

Task 30 is spare time and has no estimated hours. Hours are totals across all four members.

## Marks

| Criterion | Marks | Tasks |
|---|---|---|
| D1: Problem definition and use-case analysis | 1 | 5–8 |
| D2: System architecture and technical design | 2 | 9–11 |
| D3: Core functional implementation | 4 | 12–18 |
| D4: Initial testing and execution evidence | 1 | 19–23 |
| D5: Individual contribution and video (scored per member) | 2 | 25, 27, 28 |

## Team and module ownership

Each member needs a real technical module, their own commits, one challenge with its resolution, and a live run of their code in the video. This split is a proposal.

| Member | Name | Reg. no. | Proposed module | Tasks |
|---|---|---|---|---|
| 1 (coordinator?) | TBD | TBD | Input preprocessing, intent and entity handling | 13 |
| 2 | TBD | TBD | Dialogue state, multi-turn context and clarification | 14 |
| 3 | TBD | TBD | Data model, SQLite, domain rules and tool actions | 12, 15 |
| 4 | TBD | TBD | Response generation, interface/API and test harness | 16, 19 |

## Tasks

### Setup

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 1 | Confirm the group number, assigned topic, four members with registration numbers, coordinator and deadline | 5 Dec (1 h) | 🟡 | Group 61 and its topic are confirmed. Still needed: members, registration numbers, coordinator and deadline. |
| 2 | Assign one module to each member and agree on the contribution split | 6 Dec (1 h) | ⬜ | See the table above |
| 3 | Create the GitHub repo and Python environment | 6 Dec (1.5 h) | ⬜ | Layout: `report/`, `src/`, `tests/`, `evidence/`, `docs/`, `README.md`, `requirements.txt`, `.env.example`, `CONTRIBUTIONS.md`, `STREAM_LINK.txt`. Add `.gitignore` before the first commit. The same repo is used in Phase II. |
| 4 | Get BITS Prayogshala access and check that the environment runs there | 6 Dec (1 h) | ⬜ | Required for development and testing |

### D1: Problem definition and use cases (1 mark)

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 5 | Write the title, domain, real-world problem, target users, benefits, boundaries, measurable objectives and functional requirements | 7 Dec (2 h) | 🟡 | Draft in `docs/problem_definition.md`. Needs group review. |
| 6 | Define at least 5 distinct conversational scenarios | 7 Dec (2 h) | 🟡 | Draft has 6 use cases and 6 negative scenarios in `docs/problem_definition.md`. Needs group review. |
| 7 | Define and justify the evaluation metrics | 8 Dec (1.5 h) | ⬜ | For example: intent accuracy, task completion rate, context retention, false-success count, response time |
| 8 | Write the planned Phase II extension and submit the project details for faculty approval on Taxila | 8 Dec (1 h) | ⬜ | Title, users, problem, 5 use cases, architecture and extension. Approval is needed before Phase II work starts. Check whether Taxila wants these before the final submission. |

### D2: Architecture and design (2 marks)

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 9 | Draw the high-level diagram, component diagram, user-to-response pipeline and data flows | 9 Dec (3 h) | 🟡 | Draft in `docs/architecture.md`. Needs group review and diagram export for the report. |
| 10 | Select the model and framework, and build the technology decision table | 9 Dec (1.5 h) | 🟡 | Draft in `docs/architecture.md`. Encoder model is provisional until checked on Prayogshala. |
| 11 | Design the dialogue state and context, state persistence and module interfaces | 9 Dec (2 h) | 🟡 | Draft in `docs/architecture.md`. All four members to agree the interfaces. |

### D3: Working core implementation (4 marks)

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 12 | Create the synthetic dataset, SQLite schema and seed script | 10 Dec (2 h) | 🟡 | Member 3. No real personal data. |
| 13 | Build input preprocessing, intent handling and entity extraction | 11 Dec (4 h) | 🟡 | Member 1. Code, 93 tests and evaluation done: `docs/nlu.md`, `src/wildlife/nlu/`. 93.5% on 77 utterances (rules + encoder). Still to do: fresh test utterances from other members, run on Prayogshala, screenshots, commit. |
| 14 | Build multi-turn state, context carry-over and clarification questions | 11 Dec (4 h) | 🟡 | Member 2. Must not ask again for information already given. |
| 15 | Build the domain rules and tool actions | 11 Dec (4 h) | 🟡 | Member 3. Every action reports one of: succeeded, simulated, failed or pending approval. |
| 16 | Build response generation and the running interface or API | 12 Dec (4 h) | 🟡 | Member 4. Suggested: FastAPI. |
| 17 | Add error handling and logging | 12 Dec (2 h) | 🟡 | All members. Cover invalid input, missing information, unavailable tool and failed operation. |
| 18 | Integrate the modules, run at least 5 use cases and save the transcripts | 13 Dec (3 h) | 🟡 | Substantive original code, not just a configured hosted chatbot |

### D4: Initial tests and limitations (1 mark)

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 19 | Write and run at least 5 scenario tests with expected and actual results | 14 Dec (2.5 h) | 🟡 | Member 4, with each owner supplying cases |
| 20 | Run at least 2 negative or edge tests and the conversational quality checks | 14 Dec (2 h) | 🟡 | Include one multi-turn test that reuses earlier information, one graceful recovery, an ambiguous request and a request the system cannot fulfil |
| 21 | Run the system and tests on BITS Prayogshala and take screenshots and logs | 15 Dec (2 h) | ⬜ | |
| 22 | Measure the metrics from task 7 and record how to reproduce them | 15 Dec (2 h) | ⬜ | Model IDs, quantization, inference framework, batch size, workload, library versions and procedure. Repeat measurements where appropriate. |
| 23 | Record defects, unsuccessful scenarios, limitations and known constraints | 15 Dec (1 h) | ⬜ | |

### D5, report and submission (2 marks for contribution and video)

| # | Task | Completion time | Status | Notes |
|---|---|---|---|---|
| 24 | Finish `README.md`, `requirements.txt`, `.env.example` and the AI-assistance disclosure | 16 Dec (2 h) | 🟡 | README covers purpose, architecture, prerequisites, setup, run commands, expected input and output, tests, limitations and ownership. List meaningful AI tools, prompts and generated parts. |
| 25 | Fill in the contribution matrix and `CONTRIBUTIONS.md` | 16 Dec (1 h) | 🟡 | Files, functions, commit IDs, challenge and resolution for each member |
| 26 | Write the technical report and export it as `Group_[ID]_A1_PhaseI_Report.pdf` | 17 Dec (5 h) | ⬜ | See the report outline below. Cite sources. |
| 27 | Record the 12–20 minute screen-and-voice demo | 18 Dec (3 h) | ⬜ | All four identify themselves, explain and run their own code, and describe one challenge. Show startup, repo structure and scenarios. |
| 28 | Upload to Microsoft Stream, test access, and add the link and timestamps | 18 Dec (1 h) | ⬜ | Update `STREAM_LINK.txt`, the matrix and the report. Check faculty permissions and playback. |
| 29 | Check for secrets, tag the repo `assignment-1`, sign the declaration, run the final checklist and upload to Taxila | 19 Dec (1.5 h) | ⬜ | Report, commits and video must agree |
| 30 | Spare time for fixes, and confirm the upload worked | 19 Dec evening | ⬜ | Late submissions are not evaluated |

## Report outline

- [ ] Cover page and identification of all four members
- [ ] Abstract
- [ ] Approved problem and 5 use cases
- [ ] Requirements, objectives and evaluation metrics
- [ ] Architecture and data flow
- [ ] Design choices and technology decision table
- [ ] Source-code implementation with screenshots
- [ ] Conversation transcripts
- [ ] Test cases and results
- [ ] Limitations and planned Phase II extension
- [ ] Individual contribution matrix and signed declaration
- [ ] AI-assistance disclosure
- [ ] Stream and GitHub links
- [ ] References

## Report screenshots

Tick each one once the screenshot is saved in `evidence/`.

- [ ] Task 4: environment running on BITS Prayogshala
- [ ] Task 12: database schema and seeded synthetic data
- [ ] Tasks 13–16: each module running
- [ ] Task 17: error handling and logs
- [ ] Task 18: five working transcripts
- [ ] Tasks 19–20: test results, including multi-turn and negative tests
- [ ] Tasks 21–22: Prayogshala test run and metric measurements
- [ ] Task 29: GitHub commit history and `assignment-1` tag

## Final checklist (from the PDF)

- [ ] Four registered members, approved project and consistent project identity
- [ ] Working code and reproducible setup, with no hardcoded credentials
- [ ] Phase I technical requirements implemented and tested
- [ ] Report PDF with architecture, evidence, results and limitations
- [ ] GitHub URL, readable README, commits and phase tag
- [ ] All four individual explanations and executable demos in the video
- [ ] Stream link opens for faculty, and timestamps match the contribution matrix
- [ ] Correct LMS upload and deadline verified

## Running the completed steps

See [README.md](README.md). Code, tests and transcripts for tasks 12 and 14–20 exist; each owner still needs to review, commit and take screenshots.
