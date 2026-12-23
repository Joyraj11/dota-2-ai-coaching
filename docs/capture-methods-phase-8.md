# Compare the two ways to capture the screen

**Not needed for Phase 0.** The user postponed this test (P0-A8) to Phase 8, screen reading. See [decision 0003](decisions/0003-shorter-phase-0.md). Do it before any screen reading is built.

It finds out which method costs less on your PC. The coach does not read the screen now, and it may never do so.

1. Turn GSI off as in step 6 of the [Phase 0 guide](phase-0-guide.md), start Dota in **Borderless Window**, and start the same demo scene.
2. In the normal window, run:

```powershell
.\benchmark --seconds 60 --out capture-numbers.json
```

3. Press Alt+Tab within 15 seconds and leave Dota in front for two and a half minutes. Do not minimise it. Windows may draw a coloured border around Dota while it is captured.

The result has these numbers for each method: `frame_age_ms` is the time from Windows showing a frame to the small crop being ready (target: under 20), and `cpu_percent_of_one_core` is the CPU use of the capture program. It copies a small part of each frame and throws it away.

**Frame-rate loss.** Create the folder `C:\fps-capture`, and copy PresentMon there. Measure three conditions with three runs each, as in step 7 of the guide, reversing the order in the second round. All are in Borderless Window with GSI off:

| Name | Also running in the normal window |
|---|---|
| `borderless-gsi-off` | nothing |
| `borderless-wgc` | `.\benchmark --method wgc --seconds 330` |
| `borderless-dxcam` | `.\benchmark --method dxcam --seconds 330` |

Start PresentMon first, then the benchmark, then return to Dota, all within the 20 seconds. If that is too tight, use `--delay 40` for PresentMon and `--delay 30` for the benchmark. Then run:

```powershell
.\capture frames C:\fps-capture
```

The test is done when you have the numbers for both and one is chosen. If they are close, choose WGC, because it captures only the Dota window.

## Also postponed: icon matching

The plan asks to test icon matching on your own bot-game screenshots. That was not done in Phase 0 either, and the user postponed it to Phase 8. There is no tool for it yet. Do it before any screen reading is built.
