# Phase 0 guide for the player

This guide takes you from nothing to a finished Phase 0 report. You need one Windows 10 or 11 PC, one screen, and Dota 2.

## Read this first

- **Hero demo and bot games only.** Do not record or measure games against people.
- **There is a ban risk, and nobody except Valve can rule it out.** GSI is Valve's own feature and the game sends the data itself. But Valve has published no statement that allows coaching apps, and it has warned about programs that read data from the Dota client. Do not go on if you do not accept that.
- **This kit gives no advice.** It only records and measures.
- **It has hardly been used with a real Dota client.** Nearly all tests use made-up messages. If something here does not match what you see, stop and report it. That is a useful result.

What the kit touches: it adds one config file to Dota's folder, after asking you. It never opens the Dota process, never sends key presses or clicks, and never saves a picture. Your Steam ID, your name and the match ID are not written to disk.

### Working with one screen

Use **Borderless Window** for everything except the one fullscreen measurement. You can then press **Alt+Tab** to reach the PowerShell window and come back without Dota minimising. You never have to read two things at once: during a game you only take screenshots, and you compare them after Dota is closed.

### How long it takes

| Part | Playing or waiting time |
|---|---|
| Steps 1 to 4: install and first test | about 30 minutes |
| Step 5: four bot games | about 2 hours |
| Steps 6 and 7: compare and report | about 30 minutes |
| Step 8: frame rate | about 1 hour 45 minutes |
| Step 9: capture methods | about 1 hour |

You can stop after any step and go on another day. Do each of steps 8 and 9 in one sitting, so that the runs can be compared.

---

## Step 1. Install

1. Install Python 3.12 or newer from <https://www.python.org/downloads/windows/>. On the first page of the installer, tick **Add python.exe to PATH**.
2. On the GitHub page of this repository, choose **Code > Download ZIP**. Extract it, for example to `C:\dota-kit`.
3. Open that folder in File Explorer until you see `capture.cmd`. Right-click an empty area and choose **Open in Terminal**. On Windows 10, hold Shift, right-click and choose **Open PowerShell window here**.
4. Type this and press Enter:

```powershell
.\capture status
```

The first run takes about a minute. It is right when you see `Not set up`.

All commands below are typed in this window.

## Step 2. Connect Dota

1. Close Dota.
2. Run:

```powershell
.\capture setup
```

3. It shows the folder it found and the file it wants to write. Type `y` to agree. If it cannot find Dota, it tells you what to do.
4. Start Dota. In **Settings > Video**, set the display mode to **Borderless Window**.

The config file is what turns the feed on. You do **not** need the launch option `-gamestateintegration`. Many instructions ask for it, but the first real test worked without it. If you have already added it, you can leave it or remove it. Just do not change it between the frame-rate runs of step 8.

## Step 3. Hero demo

1. In PowerShell, run the command below. Then press Alt+Tab to go to Dota.

```powershell
.\capture record --kind demo
```

2. Start a hero demo with **Juggernaut**.
3. After 10 seconds, press Alt+Tab. **P0-A1 passes** if you see `First message from Dota received` and `Recording started`. If not, see [If something goes wrong](#if-something-goes-wrong).
4. Go back to Dota. Do these things in this order, and wait about 5 seconds after each one:
   1. Buy a Tango.
   2. Move it to another slot.
   3. Buy both parts of a Magic Wand or of any other small item, so that they combine.
   4. Sell one item.
   5. Drop one item on the ground.
   6. Pick it up again.
   7. Put one item in the stash.
5. Now do these, again about 5 seconds apart:
   1. Gain a level.
   2. Put the point into an ability.
   3. Take some damage and survive.
   4. Die, and wait until you respawn.
   5. Gain gold, die again, and buy back.
6. Leave the demo. Press Alt+Tab and then **Ctrl+C** in PowerShell. If Windows asks `Terminate batch job (Y/N)?`, either answer is fine. The recording is already saved.
7. Look at the list of changes. The same lines appeared in the window while you played:

```powershell
.\capture changes
```

It looks like this:

```text
   0:47  hero level 1 -> 2
   0:48  ability juggernaut_blade_fury: level 0 -> 1
   1:41  lost 59 health, 331 of 740 left
   2:24  died, respawn in 3 s
   2:25  bought back, gold 97451 -> 89606, next buyback in 628 s
   2:25  alive again after the buyback
```

Under the list, `Where these come from` says for each field whether Dota sent it. **If something you did is missing, send back this whole output**, together with the recording and its `.fields.json` file from the folder that `.\capture status` shows.

- Lost health is everything that lowered your health, including your own abilities. Hits close together become one line. In a long fight you get a line about every 5 seconds.
- If the demo brings you back early without a price or a cooldown, the list says `alive again ... early` instead of `bought back`.
- In the hero demo your gold stays at 99999 when you buy or sell. Only a death or a buyback lowers it. GPM is therefore meaningless there.
- `.\capture items` shows only the item changes.

**The first half of P0-A4 passes** if each thing you did is in the list. A purchase fills a slot, a move changes two slots, and a combination empties several slots and fills one. A sale and a drop look the same in the demo, because the gold does not change. Game 1 of step 5 settles that.

## Step 4. Prove that you can turn it off

Removing the config file **and restarting Dota** turns the feed off. Removing the launch option does not. Step 8 depends on this, so check it once.

1. Close Dota completely. In Task Manager, `dota2.exe` must be gone.
2. Remove the config file and start listening:

```powershell
.\capture setup --remove
.\capture verify-off
```

If you use another port than 47630, add `--port` and the number to the second command.

3. Start Dota and play a hero demo for at least one minute.
4. Press Alt+Tab, then Ctrl+C. **P0-A2 passes** if it says `No messages`. If it says `FAILED`, Dota was still running with the old config file. Close it completely and repeat.
5. Close Dota, run `.\capture setup` again, and start Dota.

`verify-off` saves nothing and does not look inside a message.

**Did it really work without the launch option?** Dota reads its launch options only when it starts. If you removed the option while Dota was running, it was still active. To see what the running Dota was started with, open **Task Manager > Details**, right-click a column heading, choose **Select columns** and tick **Command line**. Look at `dota2.exe`. If `-gamestateintegration` is not there and `.\capture record` still receives messages, the option is not needed on your PC. Please report what you see.

## Step 5. Four bot games

These games are mostly on carry heroes, because position 1 is what you play most. Together they cover three roles and both sides. You may change a hero, but keep the role, the side and the special task.

| Game | Hero | Position | Side | Special task |
|---|---|---|---|---|
| 1 | Juggernaut | 1 | Radiant | Gold and respawn check, see below. Play it to the end |
| 2 | Phantom Assassin | 1 | Dire | Roshan must die |
| 3 | Sniper | 2 | Radiant | Minimap investigation, see below |
| 4 | Crystal Maiden | 5 | Dire | Buy and place wards |

Play each game for at least 20 minutes. More is better.

**Create the lobby** (names may differ slightly in your version):

1. In Dota, choose **Play > Custom Lobbies > Create**.
2. In the lobby settings: server location **Local Host**, **Fill empty slots with bots** on, a lobby **password** so that nobody can join, and pausing allowed.
3. Take a slot on the side from the table. In Game 2 you may also turn on **Enable Cheats**. Typing `-lvlup 20` and `-gold 20000` in the chat then makes Roshan easy.

**For every game:**

1. In PowerShell, start a new recording with the position from the table:

```powershell
.\capture record --kind bot --role 1
```

2. Press Alt+Tab and play.
3. **Five times per game**, at moments that differ (early lane, low health, after a purchase, on the way to an item, late), do this:
   1. Select your own hero, so that its health and items are shown.
   2. Pause the game. The key is F9 unless you changed it.
   3. Wait 3 seconds.
   4. Press **Windows key + Print Screen**. The picture goes to `Pictures\Screenshots`.
   5. Unpause.
4. At the end, take one more screenshot of the final scoreboard. Later phases need it.
5. Press Alt+Tab, then Ctrl+C.

Start the recording again for each game, because it stores the position you typed.

**Game 1, the gold and respawn check.** The hero demo cannot show these, because its gold does not change. Do them when it is quiet, about 5 seconds apart, and note the game clock of each:

1. Buy a cheap item. Gold must fall.
2. Sell an item. Gold must rise.
3. Drop an item on the ground, then pick it up. Gold must not jump.
4. Put an item in the stash.
5. The first time you die, do **not** buy back. The list must say `died` and later `respawned`.

Look at the list with `.\capture changes` afterwards. **P0-A4 passes** if a sale and a drop look different.

**Game 3, the minimap investigation.** This checks whether Dota sends enemy positions that you cannot see. Use it in this bot game only.

1. Close Dota and run the command below. Type `BOTS ONLY` when it asks, then `y`.

```powershell
.\capture setup --investigate-minimap
```

2. Start Dota and record with:

```powershell
.\capture record --kind bot --role 2 --investigate-minimap
```

3. Take at least three of the five pauses when an enemy hero **is** visible on your minimap, and one when none is.
4. **Afterwards, turn it off:** close Dota, run `.\capture setup`, type `y`, and start Dota again.

## Step 6. Compare with your screenshots

Close Dota. Put PowerShell on the left half of the screen (Windows key + Left) and your screenshots on the right half.

```powershell
.\capture check
```

It goes through every paused moment. Find the screenshot with the same game clock and compare the lines. Answer `y` if all of them match. Answer `n` if one differs, and type the numbers of the lines that differ.

- Compare honestly. A wrong value found now is worth more than a green report.
- In Game 3 there is a line called `enemy markers`. Answer `n` and choose that line if it names a hero that was **not** visible on your minimap.
- At the end of each game it asks whether Roshan died.

**P0-A3 passes** with 20 matching moments.

## Step 7. The report

```powershell
.\capture report --check-identity
```

It asks for your Steam name and Steam ID, to search the recordings for them. Your answers are not saved. Press Enter to skip one.

It then prints what is still open and where the full report is. Open the report in Notepad. It contains:

- the signal table, with *confirmed*, *absent* or *unreliable* for each row;
- a check of every recording: continuous clock, no Steam ID;
- **Unclassified fields**: fields that Dota sent and `policy.yaml` does not know. This list is what the next version of `policy.yaml` is made from. Send it back as it is. You do not need to edit anything.

## Step 8. Frame rate

This measures what each setting costs you, including what you lose or gain by using Borderless Window instead of exclusive fullscreen. An overlay, which may come later, cannot draw over exclusive fullscreen. That makes this comparison important for you.

### Prepare once

1. Download `PresentMon-2.6.1-x64.exe` from <https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1>. PresentMon is Intel's frame-time tool. It reads events that Windows itself records.
2. Create the folder `C:\fps-tests` and put the file there.
3. Press the Start button, type `powershell`, right-click it and choose **Run as administrator**. Windows allows this kind of measurement only for administrators. Type `cd C:\fps-tests`. This is your **measuring window**. Keep the normal one open too.
4. In Dota, **Settings > Video**: turn V-Sync off and raise the frame-rate limit as far as it goes. Otherwise the limit hides the loss. Do not change any other video setting until you are done.
5. Close browsers, recorders and other programs.

### The scene

Use the same scene for every run: hero demo with Juggernaut, five enemy heroes spawned, camera on your hero in the middle, and nobody touches the mouse or keyboard.

### The five conditions

| Name | Display mode | GSI config file | GSI rate | `capture record` running |
|---|---|---|---|---|
| `fullscreen-gsi-off` | Exclusive Fullscreen | removed | - | no |
| `borderless-gsi-off` | Borderless Window | removed | - | no |
| `borderless-gsi-05` | Borderless Window | present | 0.5 | no |
| `borderless-gsi-05-capture` | Borderless Window | present | 0.5 | yes |
| `borderless-gsi-01-capture` | Borderless Window | present | 0.1 | yes |

`borderless-gsi-off` is the baseline. All others are compared with it.

**To turn GSI off:** close Dota, run `.\capture setup --remove`, and start Dota again.
**To turn it on or change the rate:** close Dota, run `.\capture setup --rate 0.5` or `.\capture setup --rate 0.1`, and start Dota again.

Before every run, `.\capture status` must say `Not set up` for a `gsi-off` condition, and `in place` with the right rate for the others. A change of the display mode needs no restart. Leave the launch options alone until all runs are done.

**If you already measured `gsi-off` by removing only the launch option, delete those files and measure again.** Dota was probably still sending.

### One run

1. Set up the condition and the scene.
2. In the measuring window, type this with the right name and run number at the end of `--output_file`:

```powershell
.\PresentMon-2.6.1-x64.exe --process_name dota2.exe --delay 20 --timed 300 --terminate_after_timed --no_console_stats --output_file fullscreen-gsi-off-1.csv
```

3. You have 20 seconds to press Alt+Tab, return to Dota and take your hands off. In Exclusive Fullscreen, Dota minimises when you leave it and comes back when you return. That is expected.
4. Set a timer on your phone for 5 minutes 30 seconds. Then go back.

### The order

Do three rounds and reverse the order in the second one, so that a warming PC does not favour one condition. The number at the end of the file name is the round.

- Round 1: from the top of the table to the bottom, files ending in `-1.csv`
- Round 2: from the bottom to the top, files ending in `-2.csv`
- Round 3: from the top to the bottom, files ending in `-3.csv`

### The result

In the normal window:

```powershell
.\capture frames C:\fps-tests
```

How to read it:

- **The average** of the GSI condition you want to use should be less than 3% below the baseline (**P0-A7**). If `borderless-gsi-01-capture` passes, use 0.1, because advice will arrive sooner. Otherwise use 0.5.
- **`fullscreen-gsi-off`** shows what Borderless Window costs you. A plus sign means that fullscreen is faster. This has no pass mark. Decide whether you accept the difference.
- **Slowest 1%** shows stutter. A clear drop matters even when the average looks fine.
- **Present mode** shows what Windows really did. `Hardware: Legacy Flip` is real exclusive fullscreen. If both modes show the same thing, Windows handled them alike, and a small difference is to be expected.
- Read the warnings below the table. If the runs of one condition differ a lot, repeat them.

## Step 9. Compare the two ways to capture the screen

The coach does not read the screen now, and it may never do so. This only finds out which method would cost less on your PC.

1. Turn GSI off as in step 8, start Dota in **Borderless Window**, and start the same demo scene.
2. In the normal window, run:

```powershell
.\benchmark --seconds 60 --out capture-numbers.json
```

3. Press Alt+Tab within 15 seconds and leave Dota in front for two and a half minutes. Do not minimise it. Windows may draw a coloured border around Dota while it is captured.

The result has these numbers for each method: `frame_age_ms` is the time from Windows showing a frame to the small crop being ready (target: under 20), and `cpu_percent_of_one_core` is the CPU use of the capture program. It copies a small part of each frame and throws it away.

**Frame-rate loss.** Create the folder `C:\fps-capture`, and copy PresentMon there. Measure three conditions in three rounds, as in step 8, all in Borderless Window with GSI off:

| Name | Also running in the normal window |
|---|---|
| `borderless-gsi-off` | nothing |
| `borderless-wgc` | `.\benchmark --method wgc --seconds 330` |
| `borderless-dxcam` | `.\benchmark --method dxcam --seconds 330` |

Start PresentMon first, then the benchmark, then return to Dota, all within the 20 seconds. If that is too tight, use `--delay 40` for PresentMon and `--delay 30` for the benchmark. Then run:

```powershell
.\capture frames C:\fps-capture
```

**P0-A8 passes** when you have the numbers for both and one is chosen. If they are close, choose WGC, because it captures only the Dota window.

## Step 10. Clean up and hand over

1. Close Dota and remove the GSI file. If you added `-gamestateintegration` to the launch options, you can remove that too:

```powershell
.\capture setup --remove
```

2. Fill in [the sign-off sheet](test-reports/phase-0-sign-off.md). It includes reading Valve's current rules and accepting or refusing the remaining risk. Only you can do that part.
3. Send back:
   - `phase-0-report.md`, from the folder that `.\capture status` shows, one level above `recordings`;
   - the two tables from `.\capture frames`;
   - `capture-numbers.json`;
   - the sign-off sheet.

Keep the recordings and the screenshots. They become the test data for all later phases. To delete everything the kit saved, delete the folder `%LOCALAPPDATA%\Dota2CoachCapture`.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `Dota sent nothing` | Run `.\capture status` and check that the config is `in place`. Restart Dota completely. If still nothing arrives, add `-gamestateintegration` in Steam under **Dota 2 > Properties > General > Launch Options**, restart Dota, and report that you needed it |
| Something you did is missing from the list of changes | Run `.\capture changes` and send back the output, the recording and its `.fields.json` file |
| The window stops showing new lines | You clicked into it, which freezes the text. Press Enter. The recording itself goes on |
| `wrong token` | Restart Dota. It still uses an older config file |
| `Refused a request` followed by a reason | If Dota data still arrives, ignore it: another program tried. If nothing else arrives, send back the exact text |
| `Port 47630 is in use` | Another capture window is open. If there is none, run `.\capture setup --port 47631` and restart Dota |
| `Messages arrived, but no match was running` | You were in the menu. Start the demo or the game while the recording runs |
| Python is not found | Install it again with **Add python.exe to PATH** ticked, then open a new PowerShell window |
| Setup cannot write the file | Close Dota and try again. If Steam is in a protected folder, run that one command in an administrator window |
| A recording is `cut short` | The window was closed before Ctrl+C. The data up to the last few seconds is kept |
| The pause key does nothing | Allow pausing in the lobby settings. If it does not work in the hero demo, take all pauses in the bot games |
| PresentMon writes no `.csv` file, or `contains no dota2.exe frames` | PresentMon was not run as administrator, or Dota was not in front |
| PresentMon says a session already exists | Add `--stop_existing_session` to the command |
