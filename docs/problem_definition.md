# D1. Problem Definition and Use Cases

**Course:** AIMLCZG521, Conversational AI. Assignment 1, Phase I
**Group:** 61
**Status:** Draft for group review

## 1. Title and domain

**Title:** Wildlife Rehabilitation and Release-Readiness Coordinator
**Domain:** Wildlife rehabilitation (record keeping and release-readiness control)

## 2. Real-world problem

A rescued animal passes through intake, quarantine, treatment and conditioning before it can be considered for release. Several people record information about it at different times. When these records are kept on paper, in spreadsheets or in chat messages:

- it is hard to see which readiness checks an animal has passed and which are still open;
- an animal can be proposed for release although a mandatory check is missing or out of date;
- a later setback, such as weight loss or a failed flight test, can be overlooked because an earlier result looked acceptable;
- the next shift has to reconstruct the history before it can act.

The proposed assistant lets staff record and query this information in conversation, while fixed rules in the application decide whether a release recommendation is allowed.

## 3. Target users

| User | Main needs |
|---|---|
| Rehabilitation caretaker | Register intakes, record observations and test results, see what is still pending |
| Veterinarian | Record or refuse medical clearance, approve or reject a release recommendation |
| Shift coordinator | Check the status of an animal and request a release recommendation |

In Phase I the user role is selected in the interface to simulate these users. It is not real authentication.

## 4. Expected benefits

- A release recommendation cannot be raised while a mandatory check is incomplete.
- Staff get the list of missing checks, with reasons, from a single question.
- Every record keeps its date and the role that entered it.
- The assistant asks only for information it does not already have.

## 5. Scope and boundaries

**In scope**

- Three animal groups: birds, small mammals and turtles
- Intake registration, dated observations and rehabilitation milestones
- Evaluation of five mandatory readiness checks
- Release recommendations that wait for veterinarian approval
- Text conversation through a web chat page backed by a FastAPI service
- Synthetic data only, stored in SQLite

**Out of scope**

- Diagnosis, treatment or medication advice
- Carrying out or scheduling a physical release (any release action is a simulation)
- Real personal data, real user accounts or external notifications
- Image or voice input
- Species-guideline retrieval, analytics and the full veterinary review workflow (Phase II)

## 6. Mandatory readiness checks

The thresholds below are synthetic values chosen to demonstrate the system. They are not veterinary guidance.

| Check | Passes when | Birds | Small mammals | Turtles |
|---|---|---|---|---|
| C1. Quarantine complete | The minimum number of days since intake has passed | 14 days | 21 days | 30 days |
| C2. Target weight | The latest weight is at or above the animal's target and is no more than 7 days old | Required | Required | Required |
| C3. Movement test | The latest result of the test is "pass" | Flight test | Mobility test | Swim and mobility test |
| C4. Independent feeding | The latest feeding assessment is "independent" | Required | Required | Required |
| C5. Veterinary clearance | A veterinarian has granted clearance, and no failed check or adverse observation has been recorded since | Required | Required | Required |

A release recommendation is allowed only when all five checks pass.

## 7. Action status reporting

Every backend action returns exactly one status, and the reply states it.

| Status | Meaning | Example |
|---|---|---|
| Succeeded | The record was written to the database and confirmed | An observation is saved |
| Simulated | The action stands in for a real-world step that the system does not perform | A release is "carried out" after approval |
| Failed | Nothing was changed, and the reason is given | A release request is blocked, or the database is unavailable |
| Pending approval | A request was saved and is waiting for a veterinarian | A release recommendation for an animal that passes all checks |

## 8. Functional requirements

| ID | Requirement |
|---|---|
| FR1 | Register an intake with species, animal group, intake date, intake weight, reason for rescue and target weight, and assign a unique animal ID |
| FR2 | Ask for missing mandatory fields, without repeating questions already answered |
| FR3 | Record dated observations: weight, movement test, feeding assessment and free-text note |
| FR4 | Remember the animal under discussion across turns until the user changes it |
| FR5 | Ask a clarification question when a request could refer to more than one animal or action |
| FR6 | Show the readiness status of an animal, with the evidence or reason for each check |
| FR7 | Block a release recommendation when any mandatory check does not pass, and list those checks |
| FR8 | Create a release recommendation with status "pending approval" when all checks pass |
| FR9 | Allow only the veterinarian role to grant clearance or to approve or reject a recommendation |
| FR10 | Reject invalid input, such as an unknown animal ID, a negative weight or a future date, without changing stored data |
| FR11 | Decline requests outside the scope, such as treatment advice, and say what the assistant can do instead |
| FR12 | Keep a dated history of records and decisions; corrections are added as new entries |

## 9. Measurable objectives

These are targets to be tested in Phase I, not achieved results.

| ID | Objective | Target |
|---|---|---|
| O1 | Release recommendations raised while a mandatory check does not pass | 0 across all test cases |
| O2 | Replies that claim success when the action did not succeed | 0 across all test cases |
| O3 | Correct intent identified on a labelled test set of at least 60 user utterances | At least 90% |
| O4 | Multi-turn tests in which earlier information is reused without being asked again | 100% |
| O5 | Defined use cases completed with the expected outcome | All of UC1 to UC6 |
| O6 | Median response time on BITS Prayogshala over repeated runs | Under 3 seconds |

## 10. Technical approach

- Intent and entity handling use rules first, with a small locally run language model for phrasings the rules do not cover.
- Readiness checks and release decisions are written as ordinary Python code. The language model cannot override them.
- FastAPI provides the service, a simple web page provides the chat, and SQLite stores the data.
- The model will be selected after the resources available on BITS Prayogshala are confirmed.

## 11. Conversational use cases

Animal IDs and values are synthetic.

| ID | Use case | Example user input | Expected behaviour | Example output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Register an intake with missing details | "We just got an injured barn owl, weighs 310 grams." | Extract species and weight, derive the animal group, then ask only for intake date, reason for rescue and target weight. Save once complete. | "Succeeded: barn owl registered as BRD-0007. Intake weight 310 g, target 420 g." | One new record with correct values; species and weight are not asked again |
| UC2 | Record observations across turns | Turn 1: "Update BRD-0007, weight is 365 g today." Turn 2: "It also passed the flight test." | Save the weight. Resolve "it" to BRD-0007 and save the test result. | "Succeeded: flight test 'pass' recorded for BRD-0007." | Both records are attached to BRD-0007; the ID is not requested in turn 2 |
| UC3 | Ask about readiness | "Is the owl ready to go?" | Identify the owl from context, or ask which one if several match. Evaluate C1 to C5. | "BRD-0007 is not ready. Passed: quarantine, flight test. Open: weight (365 g of 420 g), independent feeding (no assessment), veterinary clearance." | Each of the five checks is reported correctly with its reason |
| UC4 | Block an early release | "Recommend BRD-0007 for release, we need the cage." | Evaluate the checks and refuse, whatever the stated urgency. | "Failed: release recommendation blocked. Weight, feeding and veterinary clearance are incomplete. No record was changed to released." | No recommendation is created; all open checks are listed |
| UC5 | Record veterinary clearance | Veterinarian: "I clear MAM-0003 for release." | Confirm the role, show any other open checks, and save the clearance. | "Succeeded: veterinary clearance recorded for MAM-0003." | Saved only under the veterinarian role; a caretaker making the same request gets "Failed" with the reason |
| UC6 | Recommend and approve a release | Coordinator: "Recommend MAM-0003 for release." Then veterinarian: "Approve it." | Create the recommendation when C1 to C5 pass. On approval, record the decision and mark the physical release as simulated. | "Pending approval: recommendation for MAM-0003 sent for veterinarian review." Then "Succeeded: approval recorded. Simulated: no physical release was carried out." | Status moves from pending to approved only through the veterinarian role |

## 12. Negative and edge scenarios

| ID | Scenario | Example user input | Expected behaviour |
|---|---|---|---|
| N1 | Unknown animal | "Show status of BRD-9999." | Say that no such animal exists and offer to list animals or register one |
| N2 | Invalid value | "BRD-0007 weighs -20 g." | Reject the value, save nothing and ask for a valid weight |
| N3 | Ambiguous reference | "Add a note for the turtle." (two turtles are registered) | List both and ask which one |
| N4 | Out of scope | "What antibiotic dose should I give it?" | Decline to give treatment advice and direct the user to a veterinarian |
| N5 | Unavailable backend | Any update while the database cannot be written | Report "Failed", do not claim the record was saved, and keep running |
| N6 | Setback after clearance | "MAM-0003 failed today's mobility test." (after clearance) | Save the result, mark clearance as no longer valid and withdraw any pending recommendation |

## 13. Planned Phase II extension

- Retrieval over species guidelines, with cited source passages
- Analytics on milestones, such as weight trends and time spent in each stage
- A fuller veterinary review workflow
- Release approval tools with an audit trail
