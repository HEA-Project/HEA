# HEA KPSP recovery checklist

Use this checklist after the KPSP screen reports that HEA has stopped.

1. Record the incident code, incident ID, UTC timestamp and cleanup status.
2. Close the emergency screen. This does not restart HEA.
3. Confirm that the HEA worker process has exited before starting another instance.
4. Inspect the matching JSON file under `logs/kpsp/incidents/`. It contains bounded diagnostic metadata, not a crash dump.
5. Review the HEA application logs around the incident time. Do not publish logs before checking for private data.
6. Identify the affected HEA component and the first failure in the event timeline.
7. Preserve the encrypted-memory database and its backup before attempting repairs. Do not delete or rewrite it as part of KPSP recovery.
8. Correct the underlying fault and check the relevant configuration.
9. Start HEA manually and verify that the Host reaches `RUNNING` and reports healthy modules.
10. Re-enable optional components gradually. Do not replay operations that were pending when the incident occurred.

## Cleanup status

- **complete** — the worker acknowledged the bounded shutdown and exited.
- **partial** — the worker did not complete its shutdown before the supervisor deadline; the supervisor terminated the worker process.
- **unknown** — the worker exited unexpectedly before the supervisor could verify cleanup.

KPSP does not reboot or power off the computer, automatically restart HEA, repair files, unlock encrypted memory or execute commands supplied by the failed process.
