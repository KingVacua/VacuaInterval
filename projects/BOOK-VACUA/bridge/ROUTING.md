# Snapshot context discovery

find_project_context(query, category="all", offset=0, limit=5) searches only validated BOOK-VACUA snapshot records. Existing tools remain unchanged.

Limits: trimmed query 1-256 characters; at most 16 whitespace-separated terms; result limit 1-10; excerpts at most 400 characters. Terms are NFKC-normalized and casefolded literal substrings, not regexes. A source matches any term. Each distinct term adds 8 points for a path match, 4 for a Markdown heading match, and 1 for a text match. Ties sort by path. Scores are lexical weights, not confidence or authority.

Categories: all, canon, characters, scenes, conflicts, visual, sources, patches, working_bible. Root canon files and contexts/BOOK-VACUA/canon map to canon. Root WORKING-BIBLE*.md maps to working_bible. Other categories use the corresponding contexts/BOOK-VACUA subdirectory. Authorized files in unrecognized subdirectories remain available under all only, with null category.

Responses include total_matches, next_offset, snapshot_commit, freshness, source hashes, and matched fields. Excerpts are partial evidence; use get_project_context for bounded reading. No match returns an empty page; offsets beyond the match count are rejected. No implicit fallback, live GitHub query, external fetch, writes, or canon promotion occurs. Existing authentication covers the new tool.

Startup validates projection kinds, per-record UTF-8 size (262144 bytes), and aggregate UTF-8 size (2097152 bytes), in addition to existing core validation. The new tool repeats validation before searching.

Run the full bridge unittest suite, snapshot build and smoke test in the pinned Python 3.13 environment with declared dependencies. Local isolated tests do not prove deployed MCP compatibility.
