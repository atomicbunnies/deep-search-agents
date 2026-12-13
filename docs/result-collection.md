# Result collection and normalization

`normalize_and_deduplicate()` canonicalizes HTTP(S) URLs by normalizing scheme
and host casing, removing fragments, normalizing the root path, and sorting
query parameters. It merges exact canonical duplicates in first-seen order and
retains all originating query IDs in `NormalizedResult` and result metadata.

`collect_pages()` fetches each normalized result once. It returns successful
documents and structured failures together, so a failed page does not discard
usable sources. Collected documents retain canonical URL, requested URL, and
originating query IDs in metadata.
