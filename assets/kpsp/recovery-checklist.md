# KPSP operator recovery checklist

This checklist is for a stopped HEA application. It is not an instruction to reboot or repair the operating system.

## Before relaunching HEA

- [ ] Read the incident code, ID and UTC timestamp from the emergency screen.
- [ ] Confirm that the HEA worker is no longer running.
- [ ] Check whether cleanup completed, was partial or failed.
- [ ] Note the component named by the incident record.
- [ ] Preserve the existing project files and encrypted-memory database.
- [ ] If a local diagnostic log is referenced, inspect it locally and check for secrets before sharing any excerpt.
- [ ] Do not upload chat content, screenshots, prompts, credentials, memory database files or full environment dumps as a panic report.
- [ ] Identify and correct the underlying issue before the next launch.
- [ ] Start HEA manually and check Host/runtime health.
- [ ] Re-enable optional modules one at a time only after the core runtime is healthy.

## Do not

- Do not repeatedly relaunch HEA without understanding the incident.
- Do not delete or overwrite encrypted memory, audit logs or candidate datasets as a first response.
- Do not bypass a failed integrity check.
- Do not disable the permission gate to make the error disappear.
- Do not treat a model-generated diagnosis as proof of the cause.
- Do not assume that a complete-looking screen means every module stopped successfully.

## If the operating system itself is unstable

KPSP only supervises the HEA application. Follow the operating system's normal recovery guidance and seek help from a responsible administrator. Do not interpret the HEA screen as a report that the operating-system kernel has crashed.
