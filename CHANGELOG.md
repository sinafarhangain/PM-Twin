# Changelog

All notable changes to PM-Twin will be documented here.

The project is currently in pre-release development. The first public tag is planned as `v0.1.0-alpha` after repository hygiene, licensing, installation, and smoke-test checks are complete.

## Unreleased

- Prepare public repository metadata and contribution guidance.
- Define runtime and development dependency groups.
- Add a pre-publication repository safety check.
- **Changes results:** a failure condition that is already true is now recorded as a
  corrective repair, even if the model alerts on the same reading. Maintenance
  counts from earlier runs and experiments are not comparable.
- Resolve a machine's open alerts when its repair is recorded.
- Reject maintenance approval on stopped, completed or failed runs.
- Mark readings taken before a repair as stale in the dashboard.
- Close runs interrupted by an application restart.
- Fix CI: pin Ubuntu 24.04 and update the checkout and Python actions.
