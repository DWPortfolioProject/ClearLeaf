# Five-minute demonstration

1. Show that the app and model use localhost and that the examples are synthetic.
2. Open `examples/complete`, attach both text documents to a new case, and process with the local model. Expand evidence for the DOB and referring contact.
3. Open a new case with both files from `examples/missing`. Show the missing phone issue and the generated editable request.
4. Add a synthetic follow-up with the same patient identifiers and `Patient telephone: 202-555-0199`. Reprocess and inspect the updated result.
5. Use `examples/conflict` to show conflicting identity candidates. Resolve with an explicit correction and explanation; save the review.
6. Reopen a saved case and show its original extraction and review history. Repeat the same upload to demonstrate deduplication.
7. Display the benchmark report. Explain observed model mistakes and measured latency; do not substitute the target for a measured result.

For a scan demonstration, use the independently authored examples in `examples/independent` after generating their image fixtures with `scripts/make_scan_examples.py`.
