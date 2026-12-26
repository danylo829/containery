# Containery 1.4.0 is out!

This release adds major Docker management features—including running containers with network selection, pulling images, creating volumes and networks, universal bulk actions, live container logs, and a global command palette—alongside broad security hardening, bug fixes, and UI polish.

### Features

- **container:** Run new containers directly from the UI with port mappings, environment variables, restart policy, and network attachment
- **container:** Live container logs with Follow mode, instant line search, wrap toggle, copy, and download
- **container:** Raw JSON inspect viewer with animated icon and one-click copy
- **container:** One-click inline state filter pills (`All`, `Running`, `Stopped`) and SortableJS column reordering
- **container:** Disable command execution on the Containery container itself by default (configurable via `ALLOW_SELF_EXEC`)
- **image / volume / network:** Pull images, create volumes, and create networks via modal forms with multi-host support
- **core:** Universal bulk selection checkboxes with animated action toolbar across containers, images, networks, and volumes
- **core:** Global quick-navigation command palette (`Ctrl+K` / `Cmd+K`) and `/` search shortcut
- **core:** Masked sensitive environment variables with Show/Hide toggle and click-to-copy IDs across detail pages

### Improvements

- **dashboard:** Streamlined layout with host disk usage, uptime readout, and clean bottom navigation cards
- **about:** Enhanced About page with instance details, keyboard shortcuts, and project links
- **core:** Standardized corner rounding across all pages using concentric radius rules
- **core:** Simplified multi-host API/frontend helpers, eliminated N+1 queries, and added automated Docker-run unit/security tests
- **settings:** Added per-host Recheck button and gated actions by user permissions

### Bug Fixes

- **core:** Hardened security across auth (POST-only logout, login rate limiting, timing mitigation, session clear), RBAC (privilege escalation protection, gated prune endpoint), Docker API path/exec validation, SSRF host URL validation, CSRF handling, and CSS/XSS escaping
- **core:** Fixed Gunicorn master preloading causing stale `Docker` class instances on worker auto-reload
- **core:** Upgraded `gunicorn` to `23.0.0` and `requests` to `2.32.4`
- **core:** Fixed modal dropdown clipping, toggle switch overlaps, edit-profile modal visibility cascade, image sorting, and various frontend null-check/race-condition bugs
- **docs:** Improved code block background contrast in light theme

Feedback, issues, and contributions are welcome.
