# 6. CodeMirror 6 instead of Monaco

- Status: accepted
- Date: 2026-12-12

## Context

The spec says "IDE based on Monaco". Monaco ships ~5 MB, loads workers and fonts from its own paths, and is heavy on a weak connection; the section bundle budget is 200 KB and the player must open when the international internet is disturbed.

## Decision

The IDE is CodeMirror 6 (self-hosted packages for six languages and PostgreSQL): small, accessible (Tab leaves the editor, an `aria-label`, LTR inside RTL pages), no workers, and a `paste` handler that reports only the pasted length.

## Consequences

Syntax highlighting and basic editing, not IntelliSense. A candidate who wants a full IDE offline is not served; none is promised.
