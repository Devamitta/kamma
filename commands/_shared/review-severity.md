6. For each finding, state severity, file and line, what's wrong, why it matters, and the recommended fix. Severity definitions:
   - `blocking` — broken functionality, data loss, security hole, or a request line not met with no `Answer` accepting it. Must fix before finalizing; for a request line, build it or ask the user and record their answer.
   - `major` — significant correctness or architecture issue. Must fix before finalizing.
   - `minor` — worth fixing but not critical. Fix unless explicitly deferred.
   - `nit` — style or preference. May be skipped, but list it: the user decides.
