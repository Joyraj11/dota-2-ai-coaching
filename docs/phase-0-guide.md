# Phase 0 guide for the player

This guide takes you from nothing to a finished Phase 0 report. You need one Windows 10 or 11 PC, one screen, and Dota 2.

## Read this first

- **Hero demo and bot games only.** Do not record or measure games against people.
- **There is a ban risk, and nobody except Valve can rule it out.** GSI is Valve's own feature and the game sends the data itself. But Valve has published no statement that allows coaching apps, and it has warned about programs that read data from the Dota client. Do not go on if you do not accept that.
- **This kit gives no advice.** It only records and measures.
- **It has been used in only a few real games.** Most tests use made-up messages. If something here does not match what you see, stop and report it. That is a useful result.

What the kit touches: it adds one config file to Dota's folder, after asking you. It never opens the Dota process, never sends key presses or clicks, and never saves a picture. Your Steam ID, your name and the match ID are not written to disk.

### Working with one screen

Use **Borderless Window** for everything. You can then press **Alt+Tab** to reach the PowerShell window and come back without Dota minimising. You never have to read two things at once.

### How long it takes

| Part | Playing or waiting time |
|---|---|
| Steps 1 to 3: install and first test | about 30 minutes |
| Steps 4 and 5: three short bot games | about 45 minutes |
| Step 6: turn the feed off and prove it | about 5 minutes |
| Step 7: frame rate | about 45 minutes |
| Step 8: report and sign-off | about 15 minutes |

You can stop after any step and go on another day. Do step 7 in one sitting, so that the runs can be compared.

This is a shorter Phase 0 than the plan describes. [Decision 0003](decisions/0003-shorter-phase-0.md) lists what was relaxed and what that leaves unproven.

**Already done on the first PC:** steps 1 to 4 and games 1 and 2. Go on with the Ursa game in step 5.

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

The config file is what turns the feed on. You do **not** need the launch option `-gamestateintegration`. Many instructions ask for it, but the first real test worked without it. If you have already added it, you can leave it or remove it. Just do not change it between the frame-rate runs of step 7.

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

**The first half of P0-A4 passes** if each thing you did is in the list. A purchase fills a slot, a move changes two slots, and a combination empties several slots and fills one. A sale and a drop look the same in the demo, because the gold does not change. Game 2 of step 5 settles that.

## Step 4. Prepare the bot games

**Turn the minimap test setting on.** It checks whether Dota sends enemy positions that you cannot see. Close Dota and run the command below. Type `BOTS ONLY` when it asks, then `y`. Then start Dota.

```powershell
.\capture setup --investigate-minimap --rate 0.1
```

**Do not play against people until you have done step 6.** That step turns the setting off again.

**Create each lobby like this** (names may differ slightly in your version):

1. In Dota, choose **Play > Custom Lobbies > Create**.
2. In the lobby settings: server location **Local Host**, **Fill empty slots with bots** on, **Enable Cheats** on, and a lobby **password** so that nobody can join.
3. Take a slot on the side from the table in step 5.

## Step 5. Three short bot games

About 10 minutes each. Together they cover three heroes, three roles and both sides. You need no screenshots.

| Game | Hero | Position | Side | Special task | Done |
|---|---|---|---|---|---|
| 1 | Juggernaut | 1 | Dire | none | yes |
| 2 | Sniper | 2 | Radiant | Sell and drop an item | yes |
| 3 | Ursa | 3 | either | Respawn without buyback, Roshan | |

**For every game:** before you start the lobby game, run this with the position from the table. Play about 10 minutes, press Alt+Tab, then Ctrl+C.

```powershell
.\capture record --kind bot --role 3 --investigate-minimap
```

**Game 2, sell and drop.** At the fountain, before any gold cheat and about 5 seconds apart: buy a cheap item, sell an item, drop one, pick it up. **P0-A4 passes** if `.\capture changes` shows more gold after the sale and the same gold after the drop.

**Game 3, Ursa,** in this order:

1. Die once and wait for the normal respawn. Do not buy back or use `-respawn`. The list must say `died` and later `respawned`.
2. Type `-lvlup 25` and `-gold 20000` in the chat, and pick talents.
3. Kill Roshan and take the Aegis.

## Step 6. Turn the feed off and prove it

Removing the config file **and restarting Dota** turns the feed off. Removing the launch option does not.

1. Close Dota completely. In Task Manager, `dota2.exe` must be gone.
2. Run:

```powershell
.\capture setup --remove
.\capture verify-off
```

3. Start Dota and play a hero demo for at least one minute.
4. Press Alt+Tab, then Ctrl+C. **P0-A2 passes** if it says `No messages`. If it says `FAILED`, Dota was still running with the old config file. Close it completely and repeat. If it says `TOO SHORT`, wait longer.

`verify-off` saves nothing and does not look inside a message. If you use another port than 47630, add `--port` and the number.

You can now play normally again, or go straight on with step 7. Leave Dota open for that.

**Did it really work without the launch option?** Dota reads its launch options only when it starts. If you removed the option while Dota was running, it was still active. To see what the running Dota was started with, open **Task Manager > Details**, right-click a column heading, choose **Select columns** and tick **Command line**. Look at `dota2.exe`. If `-gamestateintegration` is not there and `.\capture record` still receives messages, the option is not needed on your PC. Please report what you see.

## Step 7. Frame rate

This compares two settings: GSI **off**, and GSI **on** at 0.1 with the recorder running. Six runs of 5 minutes, with your hands off the PC. Everything is in Borderless Window.

**Start only after `verify-off` said `No messages` in step 6, and Dota has not been restarted with GSI on since.** Otherwise you compare "on" with "on".

### Prepare once

1. Download `PresentMon-2.6.1-x64.exe` from <https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1> and put it in a new, empty folder `C:\fps-tests`. It is Intel's frame-time tool and reads what Windows itself records.
2. Press the Start button, type `powershell`, right-click it and choose **Run as administrator**. Type `cd C:\fps-tests`. This is the **measuring window**. Keep the normal one open too.
3. In Dota, **Settings > Video**: display mode **Borderless Window**, V-Sync off, frame-rate limit as high as it goes. Close browsers and other programs. Then change nothing until you are done.

### The six runs

| Block | GSI | In the normal window | Runs |
|---|---|---|---|
| A | off, as step 6 left it | `.\capture verify-off` | `borderless-gsi-off-1` |
| B | on | `.\capture record --kind demo` | `borderless-gsi-01-1`, `borderless-gsi-01-2` |
| C | off | `.\capture verify-off` | `borderless-gsi-off-2`, `borderless-gsi-off-3` |
| D | on | `.\capture record --kind demo` | `borderless-gsi-01-3` |

**Between two blocks:** press Ctrl+C in the normal window and close Dota. For **on**, run `.\capture setup --rate 0.1` and type `y`. For **off**, run `.\capture setup --remove`. Start Dota again.

**In each block:** start the command from the table in the normal window. In block A, ignore its hint to restart Dota. Then start a hero demo with Juggernaut. Spawn nothing and do not move.

- In an *on* block, the normal window must say `Recording started`.
- In an *off* block, it must say `No messages` when you press Ctrl+C at the end. If it says `FAILED`, delete that block's files and repeat the block.

**Each run:** in the measuring window, type this line with the run's name before `.csv`. For the next run, press the Up arrow and change only the name.

```powershell
.\PresentMon-2.6.1-x64.exe --process_name dota2.exe --delay 20 --timed 300 --terminate_after_timed --no_console_stats --output_file borderless-gsi-off-1.csv; [console]::Beep(800, 1500)
```

Press Alt+Tab to Dota within 20 seconds and take your hands off. A beep after about 5 and a half minutes tells you that the run is over.

### The result

In the normal window:

```powershell
.\capture frames C:\fps-tests
```

Look at the first **Change** in the line `borderless-gsi-01`.

- **Less than 3% lost** (for example `-1.4%`, or a plus sign): keep 0.1. You are done.
- **3% or more lost:** in the same sitting, measure 0.5 too. Do a block with `.\capture setup --rate 0.5` and the runs `borderless-gsi-05-1` to `-3`, then run `.\capture frames` again.
- **A warning below the table, or a clearly lower *Slowest 1%*:** send the output before you repeat anything.

At the end, close Dota and run `.\capture setup --remove`. GSI is then off again.

## Step 8. Report and sign-off

1. Run the command below. It asks for your Steam name and Steam ID, to search the recordings for them. Your answers are not saved. Press Enter to skip one.

```powershell
.\capture report --check-identity
```

2. Send back:
   - the `.jsonl.gz` and `.fields.json` files of each new bot game, from the folder that `.\capture status` shows;
   - `phase-0-report.md`, one level above that folder;
   - what `verify-off` printed, and the table from `.\capture frames`.
3. Fill in [the sign-off sheet](test-reports/phase-0-sign-off.md). It includes reading Valve's current rules and accepting or refusing the remaining risk. Only you can do that part.

The report lists every signal as *confirmed*, *absent* or *unreliable*, checks every recording, and names the tests that were relaxed. **Unclassified fields** are fields that `policy.yaml` does not know yet. You do not need to edit anything.

**Enemy positions stay marked as not proven.** The recordings suggest that Dota sends an enemy only while you can see it, but the moment after an enemy disappears was not tested. The feature stays off.

**Optional: compare a paused moment yourself.** Pause a bot game, select your own hero, wait 3 seconds and press **Windows key + Print Screen**. Later, `.\capture check` shows the recorded values of each pause, and you compare them with the screenshot. This is no longer required.

Keep the recordings. They become the test data for all later phases. To delete everything the kit saved, delete the folder `%LOCALAPPDATA%\Dota2CoachCapture`.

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
| The pause key does nothing | Allow pausing in the lobby settings. It is needed only for the optional comparison in step 8 |
| PresentMon writes no `.csv` file, or `contains no dota2.exe frames` | PresentMon was not run as administrator, or Dota was not in front |
| PresentMon says a session already exists | Add `--stop_existing_session` to the command |
