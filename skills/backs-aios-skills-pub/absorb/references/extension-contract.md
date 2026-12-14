# BACKS Extension Alignment Contract

Use this reference when adopting or adding an MCP server, SDK adapter, skill,
program, harness, agent, bot, or model. It is a design-and-evidence packet for one
change, not a registry, runtime, queue, state ledger, or new source of truth. The
extension must register with and execute through the owning BACKS seams already in
the target revision.

The aim is a thin, reversible extension that is discoverable by capability, keeps
the existing authorization and resource gates, fails visibly, and proves the real
caller-to-consumer path. A configured row, importable module, reachable socket, or
model name alone is not proof that the extension works.

BACKS Build Flow routes both native and adopted extensions to this one reference
before implementation. Native work enters directly; adopted work reaches it from
Absorb's re-engineering-spec step. Neither route creates another task packet,
workflow, registry, runtime owner, or evidence ledger.

## Route to the canonical owner

Absorb owns prior-art discovery, capability preservation, trust gates, attribution,
and the adoption spec. Route the specialized work instead of duplicating it here:

| Extension | Required owner | This contract adds |
| --- | --- | --- |
| Agent, bot, autonomous worker, long-running service | Agent Build | Registration, caller/consumer, authority, resource, and live-acceptance fields |
| Harness or evaluation runner | [Harness Optimizer](../../harness-optimizer/SKILL.md) | Entry/exit compatibility and measured no-regression evidence |
| Shared primitive or cross-caller repair | [Seam Engineering](../../seam-engineering/SKILL.md) | One owning seam, horizontal consumer sweep, structural guard |
| Any target, checkout, runtime, promotion, or live-path question | [Building with BACKS](../../building-with-backs/SKILL.md) | Exact base/candidate, destination, deployment, and observable acceptance |
| Skill | Existing skill package and registry owner | Trigger, inputs, outputs, dependencies, evidence, installation and reload proof |
| MCP, SDK, or program adapter | Existing tool catalog, adapter, dispatcher, and auth owners | Protocol mapping, schemas, deadlines, cancellation, provenance and the real advertised/requested feature: tool call, resource read, or prompt get |
| Model or inference backend | Existing provider/model catalog, capability resolver, fleet route, and resource-admission owners | Tokenizer/context and measured capability/resource evidence; no call-site model pin |

Do not create a parallel alias table, capability catalog, model roster, tool
registry, grant store, run ledger, or scheduler. If no canonical owner can be found,
record that as an unknown with the next discriminating inspection. Do not solve the
uncertainty by inventing a registry.

## Extension packet

Fill this packet inside the current Build Flow task. It is transient planning and
handoff evidence; the target's existing owners remain authoritative after landing.
Build Flow's packet remains authoritative for base, candidate, integration owner,
budget, finding IDs, and outcomes. When this packet repeats one for readability,
point to the authoritative field or immutable evidence instead of maintaining a
parallel value.

Every field and evidence check is one of:

- `observed`: include the evidence locator and observation;
- `unknown`: the boundary exists or may apply but is unverified; include
  `missing_observation` and one bounded `next_probe` and keep the gate open;
- `not_applicable`: the boundary is genuinely absent; include source evidence that
  demonstrates its absence. Never use this state for an existing gate, an
  unsupported required feature, or a check that simply was not run.

```yaml
extension:
  id: "stable capability-shaped identifier"
  kind: "mcp|sdk|skill|program|harness|agent|bot|model"
  requested_capability: "what callers need, without a model/provider name"
  source:
    upstream_identity: "project/revision, or native owner"
    license: "verified license or technique-only restriction"
    attribution_destination: "file or artifact that will retain credit"
  target:
    repository: "resolved repository"
    base_revision: "reference to authoritative immutable revision"
    candidate_revision: "reference to authoritative immutable revision when frozen"
    integration_owner: "reference to the Build Flow integration owner"
    canonical_config_or_registry: "existing source of truth"
    runtime_dispatch_owner: "existing execution seam"
    state_and_receipt_owner: "existing state/receipt seam"

contracts:
  entry:
    caller: "actual initiating code/surface"
    inputs: "typed schema, defaults, size and encoding bounds"
    preconditions: "identity, availability, capability and resource checks"
    idempotency_key: "key in the existing owner's scope, or explicit safe duplicate behavior"
    validated_request_identity: "authenticated principal plus canonical input digest"
  exit:
    consumer: "actual reader of the result"
    success: "typed result and terminal status"
    refusal: "typed denied/unavailable result"
    failure: "typed error; no swallowed exception or false success"
    artifacts: "durable receipt/provenance locations, if any"
    compatibility: "version, migration and old-caller behavior"

discovery_and_routing:
  capability_id: "canonical capability, not a model name"
  declaration_owner: "existing catalog/registry path"
  discovery_probe: "how callable/available is measured"
  routing_owner: "existing resolver/dispatcher path"
  aliases: "existing canonical normalizer, or none"
  no_name_pin_check: "proof that callers request capability/role"

protocol_mapping:
  implementation_and_version: "observed package/runtime identity and version"
  transport_mechanism: "actual transport and session mechanism"
  initialize_negotiated_version: "observed initialize result when that handshake exists"
  request_observed_version_or_feature: "version/feature observed from a real request or discovery response"
  advertised_or_requested_feature: "tool call, resource read, prompt get, or non-MCP operation actually exercised"
  source_spec: "official specification URL and retrieval date"
  semantic_mapping: "request, state, artifact and error mapping for that version"
  unsupported_features: "visible refusals; never guessed compatibility"

authority:
  request_identity_source: "request-bound identity, not process default"
  required_grants: "scope/action/argument binding"
  elevation_path: "existing explicit elevation mechanism, or none"
  effect_boundary_recheck: "where grant/policy is revalidated"
  denial_evidence: "observable refusal for guest/expired/wrong-scope cases"

context_and_resources:
  tokenizer_owner: "backend-specific tokenizer, unknown with next probe, or evidenced not_applicable"
  input_tokens_measured_by: "real measurement method"
  context_limit: "effective per-request limit"
  reserved_output_tokens: "explicit reserve"
  overflow_behavior: "refuse or intentional bounded transform; never silent truncation"
  admission_owner: "existing CPU/GPU/memory/concurrency gate"
  footprint_evidence: "weights/runtime/KV/workspace/concurrency measurements as applicable"
  deadline:
    caller_deadline: "caller wait boundary and observed result"
    worker_deadline: "provider/worker deadline when present"
  cancellation:
    requested: "request time, target and owner"
    acknowledged: "acknowledgement meaning; never assumed terminal"
    provider_terminal: "provider-confirmed terminal state, or unknown"
    interrupted_states: "input-required/auth-required/paused states preserved"
    late_or_unknown_effect: "effect status after caller stop or uncertain outcome"
    reconciliation_owner: "existing canonical job/effect owner"
  cleanup:
    owner: "existing process/session/lease/artifact owner"
    confirmed: "job-owner termination and cleanup evidence"
    capacity_release_condition: "confirmed cleanup plus canonical last-holder/reclaim policy"

observability:
  correlation_id: "stable across caller, adapter, runtime and consumer"
  telemetry: "latency, status, refusal/failure class and resource facts"
  provenance: "adapter/runtime/version/source and actual responder/worker"
  receipts: "existing receipt owner and durable locator"
  redaction: "secret and personal-data treatment"

delivery:
  compatibility_floor: "old callers and stored artifacts that must still work"
  migration: "bounded migration or none"
  revert: "files/config/version and rollback trigger"
  acceptance_surface: "source|fixture|installed|live"
  actual_acceptance: "observable caller-to-consumer behavior"
  unknowns:
    - requirement: "unknown fact"
      missing_observation: "why it is not known"
      next_probe: "one bounded discriminating check"

applicability:
  field_or_check:
    status: "observed|unknown|not_applicable"
    evidence: "observation locator, or source proof of a genuinely absent boundary"
    missing_observation: "required when status is unknown"
    next_probe: "required when status is unknown"
```

## Contract rules

### Entry and exit

Name the actual caller and consumer. Define typed input, output, refusal, failure,
terminal status, and artifact schemas. Validate before dispatch and at the effect
boundary. Missing or malformed input fails closed. Timeouts, cancellation, policy
denials, worker failures, partial results, and plan-only outputs must not be labeled
success. Preserve the correlation and idempotency key across every hop.

For streaming or asynchronous work, distinguish caller deadline, cancellation
requested, cancellation acknowledged, accepted, running, input-required,
auth-required, paused, provider-confirmed terminal-success, terminal-failure,
cancelled, and expired states. A caller timeout or cancellation acknowledgement is
not a worker terminal state and does not prove the side effect stopped. Preserve the
provider's interrupted states instead of collapsing them into failure or cancellation.
The consumer must be able to distinguish all of these observations.

### Discovery and capability routing

Callers ask for a capability, role, or typed operation. Existing discovery and
routing owners choose an available implementation from live evidence. Do not pin a
model, provider, host, agent label, or adapter name at the call site unless the
operator explicitly requested that identity and the canonical router supports it.

Keep declared, configured, reachable, callable, selected, installed, and live as
different facts. Discovery should cache expensive probes for a bounded duration
without turning a failed or stale probe into a capability claim. Unknown remains
unknown and surfaces with its reason.

### Protocol and installed-version mapping

Map the contract to the version actually installed and to the version negotiated
with the peer when the protocol and transport have an initialize negotiation. Do not
invent a universal handshake. Record separately an initialize-negotiated version and
a version or feature observed from later discovery or request behavior. Do not force
a current web specification onto an older SDK or claim that different transports
have identical auth or lifetime semantics. For MCP, exercise the capability actually
advertised or requested: a tool call, resource read, or prompt get. `tools/list`
proves neither a tool effect nor a resource/prompt feature. An HTTP connection or
stdio process is not automatically an application conversation. For A2A, preserve
the discovered interface, security and capability declaration plus task states and
artifacts; submission is not completion, and alternate bindings must keep the same
semantics.

Primary references to verify at implementation time:

- MCP specification, current basic protocol: https://modelcontextprotocol.io/specification/2026-07-28/basic
- A2A protocol specification: https://a2a-protocol.org/latest/specification/

### Authority, grants, and elevation

Reuse request-bound identity and the existing grant/policy primitive. Bind any grant
to the action, arguments, scope, identity, relevant skill/dependency revisions,
candidate, and expiry. Recheck it immediately before the effect. Process-level
defaults, UI flags, hidden labels, or possession of a tool name are not authority.
The authenticated principal and validated grant are effect authority. Protocol
request IDs and self-reported client metadata such as MCP `clientInfo` are diagnostic
or correlation facts, not identity or authority.

Owner elevation may expose more capabilities only through the existing explicit
elevation path. It must not weaken guest, tenant, destructive-action, egress, or
resource gates. Prove a permitted case and meaningful denied cases.

### Tokenizer and context

Use the tokenizer and effective context limits of the selected backend. Record the
measured input, output reserve, tool/schema overhead, memory overhead, and the
per-request limit. Never infer token capacity from a model name. Never silently
truncate prompts, tool schemas, attachments, history, or output. If an intentional
transform is part of the product contract, make it bounded, visible, and testable.
Otherwise refuse with the measured requirement and available limit.

For Transformers-backed chat, render the real chat template—including tool and
document schemas where supported—then count the rendered tokens with the installed
tokenizer. Avoid duplicate special tokens when tokenizing an already rendered
template. Source to verify against the installed version:
https://huggingface.co/docs/transformers/main_classes/tokenizer.

A deterministic CLI, skill, or program with no model/tokenization boundary records
tokenizer and context checks as `not_applicable` with source evidence. If a model or
tokenizer boundary exists, that gate remains applicable; lack of observation is
`unknown`, never `not_applicable`.

### Resources, deadline, and cancellation

Run the existing admission decision before acquisition and recheck live resource
truth at the owning boundary. For accelerator-backed work, capacity includes the
implementation footprint, runtime workspace, per-request cache/context, reserve,
and concurrency—not merely the number of loaded models. Unknown measurements do not
become free capacity.

Carry one end-to-end deadline through adapters and workers. Bound connection,
startup, idle, per-call, and shutdown waits within it. A caller deadline ends the
caller's wait; it does not by itself terminate the worker. Cancellation requests and
acknowledgements must preserve their real protocol meaning. Keep live allocations
charged to the existing job owner while work is running or its effect is unknown.
Release leases, sessions, or capacity only after the canonical job owner confirms
termination/cleanup and its reclaim or last-holder policy permits release.

Unknown or late effects reconcile through the existing job/effect owner; do not add
a second store or manufacture a terminal result. If a workflow requires confirmed
cancellation and the backend cannot prove it, that capability stays unavailable.
Terminate only locally owned child processes, and mark partial artifacts honestly.
Preserve existing parallelism and fast paths; do not add a model round-trip or human
approval to a benign hot path.

### Telemetry and provenance

One correlation ID follows the caller, selected capability, adapter, runtime,
worker, result, and consumer. Emit bounded telemetry for latency, queue/run status,
resource admission, refusals, failures, cancellation, actual implementation, and
artifact digests. Redact secrets and avoid placing credentials or private topology
in portable skills or receipts.

Provenance records the actual adapter/runtime/version and actual responder/worker,
not the destination label the UI hoped would answer. Preserve the target's current
receipt and telemetry owners instead of making another log or ledger.

### Idempotency, compatibility, and revert

Define the retry and duplicate contract before adding retries. The same idempotency
key, bound to the existing owner's scope and the validated request identity and input
digest, must not create duplicate effects. A repeated key with changed input returns
the canonical conflict or refusal; it must not silently reuse an old result.
Concurrent duplicates and uncertain post-timeout outcomes consult the existing
owner's policy and state, with no second idempotency store. Preserve compatibility
aliases through the canonical normalizer; do not copy alias vocabularies into each
consumer.

Record the old caller/storage contract, version negotiation, migration, rollback
trigger, exact revert target, and cleanup of partially created state. A causal
change receives attributable evidence. A materially incompatible contract needs an
explicit version or linked successor; do not overwrite history to make it appear
compatible.

## Required evidence

Start with one decisive RED at the owning boundary. Preserve the sealed historical
test when the intended contract changes and add a separately named successor test.
Then prove only the affected path. Apply each check whose boundary exists. Record a
genuinely absent boundary as `not_applicable` with source evidence; leave an existing
but unobserved gate `unknown` and open.

1. Schema rejects malformed input before the implementation runs.
2. Discovery reports configured, callable, and unavailable honestly.
3. Capability/role routing chooses through the canonical owner; no call-site name pin.
4. Authorized execution of the advertised/requested operation reaches the actual
   consumer with the same correlation ID; for MCP this may be a tool call, resource
   read, or prompt get.
5. Guest, expired grant, wrong scope/arguments, and disabled capability refuse visibly.
6. Context overflow cannot silently lose input; measured fit succeeds.
7. Admission refusal, caller deadline, cancellation request/acknowledgement,
   provider terminal state, interrupted states, late/unknown effect, cleanup, and
   capacity release remain distinct and attributable.
8. Repeating the idempotency key with the same validated input does not duplicate the
   effect; changed input conflicts or refuses through the canonical owner.
9. Compatibility behavior and revert are exercised against the real predecessor shape.
10. Telemetry/provenance names the actual implementation and preserves the existing receipt owner.

Run the repository's scoped lint/type/tests for the changed owners and the actual
caller-to-consumer acceptance. Do not run an unrelated broad suite merely to create
a large count. Record source, review, published, installed, and live outcomes
separately. A cassette, fixture, or local process may prove source behavior; it does
not close installed or live acceptance.

## Deterministic template walkthroughs

These examples show how to fill applicability without inventing runtime proof:

1. **Plain native CLI/skill.** For the existing deterministic
   `building-with-backs/scripts/resolve_target.py`, the caller is the Building with
   BACKS skill, the consumer is Build Flow target selection, and the checkout boundary
   is applicable. Source inspection shows no peer protocol, tokenizer/model context,
   remote admission, or provider cancellation boundary, so those fields are
   `not_applicable` with that source locator—not `unknown` and not fake evidence. An
   in-checkout target returning `ok=true`/exit 0 and an outside-checkout target
   returning `ok=false`/exit 2 exercise the real accepted/refused CLI behavior.
2. **MCP with initialize negotiation.** Record the proposal and actual peer response
   from initialize as one observation, then separately record the advertised feature
   and real request result. An older initialize result and newer request/discovery
   behavior may map to the same protocol field as distinct observations; neither is
   silently upgraded to the current specification.
3. **MCP without a universal handshake assumption.** Record the transport-specific
   mechanism and the version or feature actually observed from the request or
   discovery response. Validate the selected feature itself: call a tool, read a
   resource, or get a prompt. A successful `tools/list` is not effect proof and is
   not required for a resource-only or prompt-only extension.

These are source/template walkthroughs, not claims that an external MCP, installed
extension, or full runtime was exercised.

## Stop conditions

Stop and return **STILL-BUILDING** with the exact candidate, evidence, unknowns, and
next check when any of these remains:

- an applicable canonical registry, runtime, state, grant, admission, or receipt
  owner is not known; a genuinely absent boundary may be evidenced `not_applicable`;
- entry or exit contracts are ambiguous;
- a capability is declared but not callable through the real consumer;
- authority is process-default or inferred from UI state;
- an applicable tokenizer/context or resource-capacity fact would be guessed;
- confirmed cancellation is required but the backend cannot prove provider terminal
  state or canonical-owner cleanup; request/acknowledgement alone never closes it;
- provenance would report a desired label rather than the actual implementation;
- source proof is being used to claim installed or live acceptance.

Do not add another approval gate, registry, state file, retry loop, or model call to
hide one of these gaps. Name the missing observation and the next bounded probe.
