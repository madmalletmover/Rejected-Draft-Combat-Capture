# Rejected Draft combat log capture

An unofficial fan tool for Rejected Draft by Kuzzi, not affiliated with or endorsed by the developer. The game's log window keeps only the last 500 events. This saves every event of each fight to a text file, so you can read it later or paste it into the Compare tool of [Rejected-Draft-Helper](https://github.com/madmalletmover/Rejected-Draft-Helper).

It changes no game files or saves. It reads the combat recorder in the running game's memory.

## Use it (Windows)

1. Install [Python 3](https://www.python.org/downloads/). Nothing else is needed.
2. In Steam, right-click the game, choose **Properties**, and put this in **Launch options**:
   ```
   --remote-debugging-port=9222
   ```
3. Start the game.
4. Double-click **Start capture.bat** and leave the window open.
5. Fight as normal. Each finished fight is saved in the `logs` folder.

**When you're done, remove the launch option.** While it is set, any program on your computer can control the game window through that port.

## Notes

- Made for game version v0.9782. A game update may break it.
- Effect names are in English.
