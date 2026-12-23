# 0002. The config file turns GSI on, not the launch option

- **Date:** 23 December 2026
- **Status:** provisional. It rests on one player's report
- **Code:** `tools/capture_kit/gsi_config.py`, `capture verify-off`

## Problem

The plan (section 5.1) and many public notes say that Dota sends GSI data only with the launch option `-gamestateintegration`. In the first real test the player received data without it.

The kit used the launch option as the off switch: for test P0-A2, and for the "GSI off" conditions of the frame-rate test. If Dota ignores the option, those baselines were measured with GSI on.

## Decision

- The config file is treated as the switch. **Off** means: file removed and Dota restarted. This also holds if the launch option turns out to matter, because without a file Dota has no address to send to.
- The guide no longer asks for the launch option. It is the second thing to try when nothing arrives.
- P0-A2 now tests the removal of the file. `capture verify-off` listens on the port, saves nothing, and reports whether a message came.

## Still open

Dota may have been started before the option was removed. It would then still have been active. The guide shows how to read the command line of the running `dota2.exe` in Task Manager, and the sign-off sheet asks for the result.
