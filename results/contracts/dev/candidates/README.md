# Contracts candidates (development set)

Inputs for the `stage3-contracts-v1` / `v2` comparison. Development set only: nothing
here comes from the held-out repo.

- `petclinic.jsonl`: the 17 `immutable-data-contracts` candidates the rule finds on
  PetClinic at `e8b747a`. `versioned-api` and `event-schema-versioning` find nothing
  there, because PetClinic has no spec or schema files.
- `negatives.jsonl`: 8 hand-made wrong candidates (`repo: contracts-negatives`), one per
  "doesn't count" case in GUIDELINES.md or in a rule's documented exclusions. Each
  should be rejected. The snippets follow each rule's snippet format.

| # | Pattern | File | Why it isn't credit | Source |
|---|---|---|---|---|
| 1 | immutable-data-contracts | customers-service `Owner.java` (real) | JPA `@Entity` with setters: a database model, not a wire contract | GUIDELINES negative example |
| 2 | immutable-data-contracts | vets-service `CacheKey.java` (made up) | record used only inside one service | GUIDELINES edge case |
| 3 | immutable-data-contracts | api-gateway `ClientTimeouts.java` (made up) | `@ConfigurationProperties` record, read from properties | rule exclusion |
| 4 | versioned-api | customers-service `OwnerResource.java` (real) | `@RequestMapping("/owners")`, no spec file | GUIDELINES negative example |
| 5 | versioned-api | customers-service `pom.xml` (real) | Maven `<version>` is the build version | GUIDELINES edge case |
| 6 | versioned-api | visits-service `openapi.yaml` (made up) | spec with no version and no versioned paths | GUIDELINES edge case |
| 7 | event-schema-versioning | visits-service `VisitCreated.java` (made up) | Java event sent as plain JSON, no schema file | GUIDELINES negative example |
| 8 | event-schema-versioning | customers-service `owners.proto` (made up) | request/response `.proto` with a service and rpcs: belongs to versioned-api | GUIDELINES edge case |

Caveat: the negatives and the v2 prompt's "What is NOT credit" list come from the same
guideline, so v2 rejecting them shows it follows the guideline, not how it does on new
code. ecommerce-app (PR 45) will give `versioned-api` and `event-schema-versioning` real
candidates once it is labelled.
