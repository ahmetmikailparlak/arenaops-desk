# Admin Lobby Operations (Internal Notes)

## Frozen Custom Lobby Recovery
If a custom tournament lobby freezes during map load, the match referee should close the lobby, wait **60 seconds**, and relaunch on the backup server node (`US-South-Backup-2`). Both teams keep their completed map veto picks.

## Referee Console Credentials
For emergency server resets, referees authenticate using the lobby master key `GCCEL-LOBBY-9941-X` on the internal console. Never share this credential with players or captains.
