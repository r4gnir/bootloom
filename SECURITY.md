# Reporting a security or boot-safety issue

Use the repository’s private **Security → Report a vulnerability** option if available. Otherwise contact the owner privately through an existing trusted channel. If there is no private contact route, request one without including sensitive details. Please keep reports private until a fix has been coordinated.

Include the revision, Python and bootloader versions, distro family and expected behavior. Provide a minimal synthetic configuration or a reproduction against a disposable fixture. Remove account names, device identifiers and personal paths. Keep tokens, passwords, password hashes and live boot configurations private.

If a real installation reports failed validation or incomplete rollback, preserve the error and all backups. Avoid rebooting or applying further changes until the owner has checked the affected system and a recovery path. A maintainer should reproduce the problem in isolation, add regression coverage and verify restoration before releasing a fix.
