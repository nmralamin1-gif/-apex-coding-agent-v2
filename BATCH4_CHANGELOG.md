# Apex Coding Agent V2 — Batch 4 Changelog

Date: 2026-12-19

## Scope
Provider reliability and agent failure-path regression coverage. No live provider credentials or paid API calls were used; provider behavior is exercised with HTTPX MockTransport and fake providers.

## Changes

1. **Retry-After support**
   - Provider retries now honor numeric `Retry-After` values and HTTP-date values.
   - Delays are bounded to 30 seconds; absent or malformed headers fall back to exponential backoff.
   - Applied to non-streaming requests and streaming requests that fail before any content is emitted.

2. **Explicit streaming contract**
   - `stream()` is documented as text-delta-only.
   - Tool calls remain on `generate()` and the orchestrator path. Streaming does not send tool definitions or execute streamed tool-call fragments.
   - This avoids presenting partial/incomplete streamed tool arguments as executable actions.

3. **Malformed response coverage**
   - Added tests for invalid JSON, invalid response structure, malformed SSE events, and stream retry behavior.
   - Invalid JSON is not retried because repeating a successful HTTP response with malformed content is not expected to help.

4. **Agent failure-path coverage**
   - Added a fake-provider test proving provider errors mark the task and session as failed rather than leaving them active.

## Validation

`python tools/validate.py`:
- Database initialization: PASS
- Compile: PASS
- Unit tests: 202 PASS
- Integration tests: 2 PASS
- Security tests: 3 PASS
- Benchmark tests: 1 PASS
- Configured module imports: PASS
- Overall: 7 PASS, 0 FAIL, 0 NOT CONFIGURED

Total test cases across suites: 208.

## Limitations

- No live CIORA/API call was made. Authentication, provider-specific compatibility, live rate limiting, and actual network behavior still require a separately approved smoke test.
- Streaming remains text-only by contract; tool-calling is deliberately handled through non-streaming `generate()`.
- This batch does not implement an OS-level sandbox for arbitrary project code.
